"""Safety boundaries and ownership tracking for live test writes."""

from contextlib import contextmanager
from itertools import islice
from uuid import uuid4

from bson import ObjectId
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.db import FAVORITES, LISTINGS
from app.favorites import favorite_document


ATLAS_HOST = "clustertestapwi.2nzcpsj.mongodb.net"
ATLAS_DATABASE = "sample_airbnb"
ATLAS_USER = "airbnb-explorer"
ATLAS_ROLE = "airbnbExplorer"
EXPECTED_PRIVILEGES = {
    "": {"dbStats", "listCollections"},
    LISTINGS: {"collStats", "createIndex", "find", "listIndexes"},
    FAVORITES: {"collStats", "createCollection", "createIndex", "find",
                "insert", "listIndexes", "remove", "update"},
}
MAX_CANDIDATES = 20


class UnsafeAtlasTest(RuntimeError):
    """The test target could not be proven safe for writes."""


class AtlasTestError(RuntimeError):
    """Unexpected Atlas failure safe for pytest reports."""


@contextmanager
def atlas_operation(operation):
    try:
        yield
    except PyMongoError as error:
        category = type(error).__name__
    else:
        return
    # The caller of a context manager may still be handling the driver
    # exception, even after this generator has left its except block.
    try:
        raise AtlasTestError(f"{operation}: {category}.") from None
    except AtlasTestError as sanitized:
        sanitized.__context__ = None
        raise


def verify_settings(settings):
    target = settings.host, settings.database, settings.username
    if target != (ATLAS_HOST, ATLAS_DATABASE, ATLAS_USER):
        raise UnsafeAtlasTest("Usa el host, la base y el usuario dedicado del proyecto.")


def verify_connection(mongo):
    verify_settings(mongo.settings)
    try:
        info = mongo.client.admin.command("connectionStatus", showPrivileges=True)["authInfo"]
        identity = info["authenticatedUsers"]
        roles = info["authenticatedUserRoles"]
        privileges = {}
        for privilege in info["authenticatedUserPrivileges"]:
            resource = privilege["resource"]
            if set(resource) != {"db", "collection"} or resource["db"] != ATLAS_DATABASE:
                raise UnsafeAtlasTest("Atlas devolvió privilegios fuera de la base autorizada.")
            privileges.setdefault(resource["collection"], set()).update(privilege["actions"])
    except (PyMongoError, KeyError, TypeError):
        raise UnsafeAtlasTest("Atlas no confirmó la identidad y los privilegios de la sesión.") from None

    if (
        identity != [{"user": ATLAS_USER, "db": "admin"}]
        or roles != [{"role": ATLAS_ROLE, "db": "admin"}]
        or privileges != EXPECTED_PRIVILEGES
    ):
        raise UnsafeAtlasTest("La sesión de Atlas tiene una identidad, un rol o permisos inesperados.")


class TestFavorites:
    """Track write attempts by unique ID and an ownership marker."""

    __test__ = False

    def __init__(self, collection):
        self.collection = collection
        self.marker = f"MAI-01-B test {uuid4().hex}"
        self.attempted_ids = []

    def insert(self, document):
        record = {**document, "_id": ObjectId()}
        self.attempted_ids.append(record["_id"])
        self.collection.insert_one(record)
        return record

    def claim(self, listing_ids):
        for listing_id in islice(listing_ids, MAX_CANDIDATES):
            try:
                return self.insert(favorite_document(listing_id, self.marker))
            except DuplicateKeyError as error:
                if (error.details or {}).get("keyPattern") != {"listing_id": 1}:
                    raise
        raise RuntimeError("No se pudo reservar un favorito en la selección acotada.")

    def cleanup(self):
        if not self.attempted_ids:
            return
        owned = {
            "_id": {"$in": self.attempted_ids},
            # A write can succeed before its acknowledgement is lost. Both
            # predicates must match a record prepared by this execution.
            "notes": {"$regex": "^" + self.marker},
        }
        with atlas_operation("Eliminar favoritos de prueba propios"):
            self.collection.delete_many(owned)
        with atlas_operation("Comprobar la limpieza de favoritos de prueba"):
            if self.collection.count_documents(owned):
                raise RuntimeError("Persisten documentos de prueba de esta ejecución.")
