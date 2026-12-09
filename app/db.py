"""Mongo client lifecycle shared by Flask and command-line tools."""

from threading import Lock

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.config import ConfigurationError, MongoSettings


LISTINGS = "listingsAndReviews"
FAVORITES = "favorites"


class DatabaseUnavailable(RuntimeError):
    """Atlas could not be contacted or did not accept the credentials."""


class Mongo:
    """One lazy, pooled client for the lifetime of this instance."""

    def __init__(self, settings: MongoSettings, factory=MongoClient):
        self.settings = settings
        self._factory = factory
        self._client = None
        self._lock = Lock()

    @property
    def client(self):
        with self._lock:
            if self._client is None:
                try:
                    self._client = self._factory(
                        host=f"mongodb+srv://{self.settings.host}",
                        username=self.settings.username,
                        password=self.settings.resolve_password(),
                        authSource="admin",
                        tls=True,
                        tz_aware=True,
                        connectTimeoutMS=self.settings.timeout_ms,
                        serverSelectionTimeoutMS=self.settings.timeout_ms,
                        timeoutMS=self.settings.timeout_ms,
                    )
                except (ConfigurationError, PyMongoError):
                    raise DatabaseUnavailable("No se pudo iniciar la conexión con MongoDB.") from None
            return self._client

    @property
    def database(self):
        return self.client[self.settings.database]

    def ping(self):
        try:
            self.client.admin.command("ping")
        except PyMongoError:
            raise DatabaseUnavailable("MongoDB no está disponible.") from None

    def close(self):
        with self._lock:
            if self._client is not None:
                self._client.close()
                self._client = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
