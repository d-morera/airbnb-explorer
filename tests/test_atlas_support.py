import io
import logging
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import MagicMock, Mock, call

import pytest
from pymongo.errors import AutoReconnect, ConnectionFailure, DuplicateKeyError, NetworkTimeout, OperationFailure

from app.config import MongoSettings
from tests.atlas_support import (
    ATLAS_DATABASE, ATLAS_ROLE, ATLAS_USER, EXPECTED_PRIVILEGES,
    MAX_CANDIDATES, AtlasTestError, TestFavorites, UnsafeAtlasTest,
    suppress_pymongo_logs, verify_connection, verify_settings,
)
from tests.test_atlas import candidate_ids


ATLAS_HOST = "isolated.example.mongodb.net"


@pytest.fixture(autouse=True)
def approved_test_host(monkeypatch):
    monkeypatch.setenv("AIRBNB_TEST_ATLAS_HOST", ATLAS_HOST)


def settings(host=ATLAS_HOST, database=ATLAS_DATABASE, username=ATLAS_USER):
    return MongoSettings(host, username, database, password="synthetic test value")


@pytest.fixture
def session():
    mongo = Mock(settings=settings())
    status = {
        "authenticatedUsers": [{"user": ATLAS_USER, "db": "admin"}],
        "authenticatedUserRoles": [{"role": ATLAS_ROLE, "db": "admin"}],
        "authenticatedUserPrivileges": [
            {"resource": {"db": ATLAS_DATABASE, "collection": name}, "actions": list(actions)}
            for name, actions in EXPECTED_PRIVILEGES.items()
        ],
    }
    mongo.client.admin.command.return_value = {"authInfo": status}
    return mongo, status


def test_accepts_verified_dedicated_connection(session):
    mongo, _ = session
    verify_connection(mongo)
    mongo.client.admin.command.assert_called_once_with("connectionStatus", showPrivileges=True)


@pytest.mark.parametrize("overrides", [
    {"host": "other.example.mongodb.net"}, {"database": "other"}, {"username": "admin"},
])
def test_rejects_bad_target_before_connecting(overrides):
    mongo = Mock(settings=settings(**overrides))
    with pytest.raises(UnsafeAtlasTest):
        verify_settings(mongo.settings)
    with pytest.raises(UnsafeAtlasTest):
        verify_connection(mongo)
    mongo.client.admin.command.assert_not_called()


def test_requires_explicit_atlas_test_host(monkeypatch):
    monkeypatch.delenv("AIRBNB_TEST_ATLAS_HOST")
    with pytest.raises(UnsafeAtlasTest, match="AIRBNB_TEST_ATLAS_HOST"):
        verify_settings(settings())


@pytest.mark.parametrize("field,value", [
    ("authenticatedUsers", [{"user": "administrator", "db": "admin"}]),
    ("authenticatedUserRoles", [{"role": "atlasAdmin", "db": "admin"}]),
    ("authenticatedUserPrivileges", []),
])
def test_rejects_changed_session_identity_or_privileges(session, field, value):
    mongo, info = session
    info[field] = value
    with pytest.raises(UnsafeAtlasTest):
        verify_connection(mongo)


def test_rejects_extra_privileges_and_status_failure(session):
    mongo, info = session
    original = deepcopy(info)
    info["authenticatedUserPrivileges"].append({
        "resource": {"db": "other", "collection": ""}, "actions": ["find"],
    })
    with pytest.raises(UnsafeAtlasTest):
        verify_connection(mongo)
    mongo.client.admin.command.return_value = {"authInfo": original}
    mongo.client.admin.command.side_effect = ConnectionFailure("private diagnostic")
    with pytest.raises(UnsafeAtlasTest) as caught:
        verify_connection(mongo)
    assert "private diagnostic" not in str(caught.value)


def duplicate_listing():
    return DuplicateKeyError("duplicate", 11000, {"keyPattern": {"listing_id": 1}})


def test_retries_listing_collision_and_filters_cleanup_by_ownership():
    collection = Mock()
    collection.insert_one.side_effect = [duplicate_listing(), None]
    collection.count_documents.return_value = 0
    run = TestFavorites(collection)
    claimed = run.claim(["first", "second"])
    assert claimed["listing_id"] == "second"
    attempts = [invocation.args[0] for invocation in collection.insert_one.call_args_list]
    assert [row["listing_id"] for row in attempts] == ["first", "second"]
    run.cleanup()
    query = {"_id": {"$in": [row["_id"] for row in attempts]}, "notes": {"$regex": "^" + run.marker}}
    assert collection.delete_many.call_args == call(query)
    assert collection.count_documents.call_args == call(query)


def test_stops_after_bounded_listing_collisions():
    collection = Mock()
    collection.insert_one.side_effect = duplicate_listing()
    run = TestFavorites(collection)
    with pytest.raises(RuntimeError, match="selección acotada"):
        run.claim(map(str, range(MAX_CANDIDATES + 100)))
    assert collection.insert_one.call_count == MAX_CANDIDATES


@pytest.mark.parametrize("error", [
    DuplicateKeyError("other index", 11000, {"keyPattern": {"_id": 1}}),
    ConnectionFailure("network"),
])
def test_does_not_retry_other_errors(error):
    collection = Mock()
    collection.insert_one.side_effect = error
    with pytest.raises(type(error)):
        TestFavorites(collection).claim(["first", "second"])
    assert collection.insert_one.call_count == 1


@pytest.mark.parametrize("kind", [AutoReconnect, NetworkTimeout, OperationFailure])
def test_unexpected_read_errors_are_sanitized(kind):
    database = MagicMock()
    database["favorites"].distinct.side_effect = kind("PRIVATE_SYNTHETIC_READ")
    with pytest.raises(AtlasTestError, match=f"Leer candidatos.*{kind.__name__}") as caught:
        candidate_ids(database)
    assert "PRIVATE_SYNTHETIC_READ" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    database["favorites"].distinct.assert_called_once()


@pytest.mark.parametrize(("method", "message"), [
    ("delete_many", "Eliminar favoritos"),
    ("count_documents", "Comprobar la limpieza"),
])
def test_cleanup_network_error_is_reported_without_private_details(method, message):
    collection = Mock()
    getattr(collection, method).side_effect = AutoReconnect("PRIVATE_SYNTHETIC_CLEANUP")
    owner = TestFavorites(collection)
    owner.attempted_ids.append("synthetic-owned-id")
    with pytest.raises(AtlasTestError, match=f"{message}.*AutoReconnect") as caught:
        owner.cleanup()
    assert "PRIVATE_SYNTHETIC_CLEANUP" not in str(caught.value)
    assert caught.value.__context__ is None
    collection.delete_many.assert_called_once()


def test_pytest_reports_both_main_and_cleanup_failures_safely(tmp_path):
    failing_test = tmp_path / "test_atlas_reporting.py"
    failing_test.write_text("""
from unittest.mock import MagicMock
import pytest
from pymongo.errors import AutoReconnect
from tests.test_atlas import candidate_ids, make_run, run

@pytest.fixture
def mongo():
    connection = MagicMock()
    connection.database["favorites"].distinct.side_effect = AutoReconnect("PRIVATE_READ_MARKER")
    connection.database["favorites"].delete_many.side_effect = AutoReconnect("PRIVATE_CLEANUP_MARKER")
    return connection

def test_read_and_teardown(mongo, run):
    run.attempted_ids.append("synthetic-owned-id")
    candidate_ids(mongo.database)
""", encoding="utf-8")
    project = Path(__file__).resolve().parents[1]
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--tb=short", "-c",
         str(project / "pytest.ini"), str(failing_test)],
        cwd=project,
        env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTEST_ADDOPTS": ""},
        capture_output=True, text=True, timeout=15, check=False,
    )
    output = run.stdout + run.stderr
    assert run.returncode == 1
    assert "1 failed" in output
    assert "1 error" in output
    assert "Leer candidatos para favoritos: AutoReconnect." in output
    assert "Eliminar favoritos de prueba propios: AutoReconnect." in output
    assert "PRIVATE_READ_MARKER" not in output
    assert "PRIVATE_CLEANUP_MARKER" not in output



@pytest.mark.parametrize("fails", [False, True])
def test_suppresses_explicit_driver_debug_and_restores_logging(caplog, monkeypatch, fails):
    child = logging.getLogger("pymongo.command")
    parent = logging.getLogger("pymongo")
    unrelated = logging.getLogger("airbnb.synthetic")
    direct_output = io.StringIO()
    monkeypatch.setattr(child, "handlers", [logging.StreamHandler(direct_output)])
    monkeypatch.setattr(child, "disabled", False)
    monkeypatch.setattr(child, "propagate", True)
    caplog.set_level(logging.INFO, logger=unrelated.name)
    caplog.set_level(logging.DEBUG, logger=child.name)
    settings = [(logger, logger.level, logger.disabled, logger.propagate, logger.handlers)
                for logger in (parent, child)]

    def emit():
        with suppress_pymongo_logs():
            child.debug("synthetic response %s", {"reply": "PRIVATE_SYNTHETIC_REPLY"})
            unrelated.info("registro ajeno conservado")
            if fails:
                raise RuntimeError("fallo sintético")
    if fails:
        with pytest.raises(RuntimeError, match="fallo sintético"):
            emit()
    else:
        emit()
    assert "PRIVATE_SYNTHETIC_REPLY" not in caplog.text
    assert "PRIVATE_SYNTHETIC_REPLY" not in direct_output.getvalue()
    assert "registro ajeno conservado" in caplog.text
    for logger, level, disabled, propagate, handlers in settings:
        assert (logger.level, logger.disabled, logger.propagate) == (level, disabled, propagate)
        assert logger.handlers is handlers
    child.debug("registro restaurado")
    assert "registro restaurado" in caplog.text
    assert "registro restaurado" in direct_output.getvalue()
