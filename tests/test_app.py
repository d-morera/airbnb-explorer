from unittest.mock import Mock

import pytest
from pymongo.errors import ConnectionFailure

from app import create_app
from app.config import ConfigurationError, MongoSettings
from app.db import Mongo


HOST = "cluster.example.mongodb.net"
SYNTHETIC_PASSWORD = "sample@:/?#[]%&+ password"


def test_environment_and_private_representation():
    settings = MongoSettings.from_env({
        "AIRBNB_MONGO_HOST": HOST,
        "AIRBNB_MONGO_PASSWORD": SYNTHETIC_PASSWORD,
        "AIRBNB_MONGO_DATABASE": "testing",
        "AIRBNB_MONGO_TIMEOUT_MS": "2000",
    })
    assert settings.username == "airbnb-explorer"
    assert settings.database == "testing"
    assert settings.timeout_ms == 2000
    assert settings.resolve_password() == SYNTHETIC_PASSWORD
    assert SYNTHETIC_PASSWORD not in repr(settings)


@pytest.mark.parametrize("env", [
    {},
    {"AIRBNB_MONGO_HOST": "mongodb+srv://unsafe.example.com"},
    {"AIRBNB_MONGO_HOST": "mongodb.net"},
    {"AIRBNB_MONGO_HOST": HOST, "AIRBNB_MONGO_TIMEOUT_MS": "invalid"},
    {"AIRBNB_MONGO_HOST": HOST, "AIRBNB_MONGO_TIMEOUT_MS": "0"},
    {"AIRBNB_MONGO_HOST": HOST, "AIRBNB_MONGO_PASSWORD": ""},
    {"AIRBNB_MONGO_HOST": HOST, "AIRBNB_MONGO_DATABASE": "a/b"},
])
def test_config_rejects_invalid_values(env):
    with pytest.raises(ConfigurationError):
        MongoSettings.from_env(env)


def test_keychain_is_used_only_for_project_user(monkeypatch):
    monkeypatch.setattr("app.config.sys.platform", "darwin")
    read = Mock(return_value=SYNTHETIC_PASSWORD.encode())
    monkeypatch.setattr("app.config.read_generic_password", read)
    assert MongoSettings(HOST, "airbnb-explorer").resolve_password() == SYNTHETIC_PASSWORD
    read.assert_called_once_with("Airbnb Explorer MongoDB Atlas", "airbnb-explorer")
    with pytest.raises(ConfigurationError):
        MongoSettings(HOST, "unrelated-user").resolve_password()
    assert read.call_count == 1


def test_keychain_failure_is_sanitized(monkeypatch):
    monkeypatch.setattr("app.config.sys.platform", "darwin")
    monkeypatch.setattr("app.config.read_generic_password", Mock(side_effect=OSError(SYNTHETIC_PASSWORD)))
    with pytest.raises(ConfigurationError) as caught:
        MongoSettings(HOST, "airbnb-explorer").resolve_password()
    assert SYNTHETIC_PASSWORD not in str(caught.value)


def test_health_uses_one_client_and_never_puts_password_in_uri():
    factory = Mock()
    settings = MongoSettings(HOST, "user", password=SYNTHETIC_PASSWORD)
    with Mongo(settings, factory=factory) as mongo:
        app = create_app(mongo=mongo)
        app.config["TESTING"] = True
        assert factory.call_count == 0
        with app.test_client() as client:
            assert client.get("/health").json == {"status": "ok"}
            assert client.get("/health").status_code == 200
        assert factory.call_count == 1
        options = factory.call_args.kwargs
        assert options["tls"] is True
        assert options["host"] == f"mongodb+srv://{HOST}"
        assert options["password"] == SYNTHETIC_PASSWORD
        factory.return_value.close.assert_not_called()
        assert factory.return_value.admin.command.call_count == 2
    factory.return_value.close.assert_called_once()


def test_health_returns_sanitized_503():
    factory = Mock()
    factory.return_value.admin.command.side_effect = ConnectionFailure(SYNTHETIC_PASSWORD)
    with Mongo(MongoSettings(HOST, "user", password=SYNTHETIC_PASSWORD), factory=factory) as mongo:
        with create_app(mongo=mongo).test_client() as client:
            response = client.get("/health")
    assert response.status_code == 503
    assert response.json == {"status": "unavailable"}
    assert SYNTHETIC_PASSWORD not in response.get_data(as_text=True)


@pytest.mark.parametrize("secret", [
    "conventional123", "árbol\nlínea", "a\rb", "ends-with-CR\r", "final\n",
    "  trailing and leading spaces  ", SYNTHETIC_PASSWORD, "610d62",
])
def test_keychain_preserves_utf8_bytes_exactly(monkeypatch, secret):
    monkeypatch.setattr("app.config.sys.platform", "darwin")
    read = Mock(return_value=secret.encode())
    monkeypatch.setattr("app.config.read_generic_password", read)
    assert MongoSettings(HOST, "airbnb-explorer").resolve_password() == secret


@pytest.mark.parametrize("data", [None, b""])
def test_missing_or_empty_keychain_credentials_fail(monkeypatch, data):
    monkeypatch.setattr("app.config.sys.platform", "darwin")
    monkeypatch.setattr("app.config.read_generic_password", Mock(return_value=data))
    with pytest.raises(ConfigurationError, match="no está disponible"):
        MongoSettings(HOST, "airbnb-explorer").resolve_password()


def test_keychain_invalid_utf8_fails_without_exposing_bytes(monkeypatch):
    monkeypatch.setattr("app.config.sys.platform", "darwin")
    monkeypatch.setattr("app.config.read_generic_password", Mock(return_value=b"secret\xff"))
    with pytest.raises(ConfigurationError, match="UTF-8") as caught:
        MongoSettings(HOST, "airbnb-explorer").resolve_password()
    assert "secret" not in str(caught.value)
    assert caught.value.__suppress_context__
