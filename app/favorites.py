"""Persistence contract and non-destructive initialization for favorites."""

import re
from datetime import datetime, timezone

from pymongo import ASCENDING
from pymongo.errors import CollectionInvalid, OperationFailure, PyMongoError

from app.db import FAVORITES, LISTINGS, DatabaseUnavailable


NOTES_LIMIT = 1000
UNIQUE_INDEX = "listing_id_unique"
# Python also treats ASCII information separators as whitespace.
LISTING_ID_BODY = r"[^\s\x1c-\x1f]+"
LISTING_ID_PATTERN = rf"(*UCP)\A{LISTING_ID_BODY}\z"
VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "listing_id", "notes", "created_at", "updated_at"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "objectId"},
            "listing_id": {"bsonType": "string", "minLength": 1, "pattern": LISTING_ID_PATTERN},
            "notes": {"bsonType": "string", "maxLength": NOTES_LIMIT},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
        },
    }
}


class InitializationError(RuntimeError):
    """Schema or index differs from the expected contract."""


def validate_listing_id(listing_id: str) -> None:
    if not isinstance(listing_id, str) or re.fullmatch(LISTING_ID_BODY, listing_id) is None:
        raise ValueError("El identificador del alojamiento debe ser una cadena sin espacios.")


class ListingNotFound(LookupError):
    """No listing matches the validated reference."""


def require_listing(database, listing_id: str) -> None:
    """Check that the reference exists without reading the full listing."""
    validate_listing_id(listing_id)
    try:
        listing = database[LISTINGS].find_one({"_id": listing_id}, {"_id": 1})
    except PyMongoError:
        raise DatabaseUnavailable("No se pudo verificar el alojamiento en MongoDB.") from None
    if listing is None:
        raise ListingNotFound("El alojamiento indicado no existe.")


def favorite_document(listing_id: str, notes: str = "") -> dict:
    validate_listing_id(listing_id)
    if not isinstance(notes, str) or len(notes.strip()) > NOTES_LIMIT:
        raise ValueError("La anotación debe ser texto de hasta 1000 caracteres.")
    now = datetime.now(timezone.utc)
    return {"listing_id": listing_id, "notes": notes.strip(), "created_at": now, "updated_at": now}


def ensure_resources(database):
    """Create only the project's collection and its missing unique index."""
    listings = database[LISTINGS]
    sample = listings.find_one({}, {"_id": 1})
    if sample is None or not isinstance(sample["_id"], str):
        raise InitializationError("Se necesita el dataset oficial con identificadores de cadena.")

    collection_filter = {"name": FAVORITES}

    def metadata_for_favorites():
        return next(database.list_collections(filter=collection_filter), None)

    metadata = metadata_for_favorites()
    if metadata is None:
        try:
            database.create_collection(FAVORITES, check_exists=False, validator=VALIDATOR)
        except (CollectionInvalid, OperationFailure):
            # A concurrent initializer may have created the namespace.
            metadata = metadata_for_favorites()
            if metadata is None:
                raise
        else:
            metadata = metadata_for_favorites()
    if metadata is None or metadata.get("type") != "collection":
        raise InitializationError("No se pudo verificar la colección favorites.")
    options = metadata.get("options", {})
    if (
        options.get("validator") != VALIDATOR
        or options.get("validationLevel", "strict") != "strict"
        or options.get("validationAction", "error") != "error"
        or options.get("collation", {}).get("locale", "simple") != "simple"
    ):
        raise InitializationError("favorites tiene opciones o un validador diferentes del contrato.")
    collection = database[FAVORITES]

    def compatible(index):
        return (
            index["key"] == [("listing_id", ASCENDING)]
            and index.get("unique") is True
            and not index.get("sparse")
            and "partialFilterExpression" not in index
            and index.get("collation", {}).get("locale", "simple") == "simple"
        )

    indexes = collection.index_information()
    if any(compatible(index) for index in indexes.values()):
        return
    if UNIQUE_INDEX in indexes or any(
        index["key"] == [("listing_id", ASCENDING)] for index in indexes.values()
    ):
        raise InitializationError("Hay un índice sobre listing_id incompatible con el contrato.")
    collection.create_index([("listing_id", ASCENDING)], name=UNIQUE_INDEX, unique=True)
    if not any(compatible(index) for index in collection.index_information().values()):
        raise InitializationError("No se pudo verificar el índice único de favorites.")
