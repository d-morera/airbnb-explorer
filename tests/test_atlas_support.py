from copy import deepcopy
from unittest.mock import Mock, call

import pytest
from pymongo.errors import ConnectionFailure, DuplicateKeyError

from app.config import MongoSettings
from tests.atlas_support import (
    ATLAS_DATABASE, ATLAS_HOST, ATLAS_ROLE, ATLAS_USER, EXPECTED_PRIVILEGES,
    MAX_CANDIDATES, TestFavorites, UnsafeAtlasTest, verify_connection, verify_settings,
)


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
