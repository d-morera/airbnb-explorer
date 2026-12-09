"""Opt-in real Atlas checks. Only documents owned by this test are removed."""

import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from bson import ObjectId
from pymongo.errors import DuplicateKeyError, OperationFailure

from app.config import MongoSettings
from app.db import FAVORITES, LISTINGS, Mongo
from app.favorites import ensure_resources, favorite_document


pytestmark = [
    pytest.mark.atlas,
    pytest.mark.skipif(os.environ.get("AIRBNB_TEST_ATLAS") != "1", reason="Atlas opt-in"),
]


@pytest.fixture(scope="module")
def mongo():
    with Mongo(MongoSettings.from_env()) as connection:
        yield connection


def test_ping_and_read_real_listing(mongo):
    mongo.ping()
    listing = mongo.database[LISTINGS].find_one({}, {"_id": 1, "price": 1})
    assert listing is not None
    assert isinstance(listing["_id"], str)


def test_initialization_is_idempotent(mongo):
    database = mongo.database
    ensure_resources(database)
    before = database[FAVORITES].index_information()
    ensure_resources(database)
    assert database[FAVORITES].index_information() == before


def test_isolated_favorite_lifecycle(mongo):
    database = mongo.database
    ensure_resources(database)
    favorites = database[FAVORITES]
    existing = set(favorites.distinct("listing_id"))
    listing_id = next((
        row["_id"] for row in database[LISTINGS].find({}, {"_id": 1}).limit(len(existing) + 1)
        if row["_id"] not in existing
    ), None)
    if listing_id is None:
        pytest.skip("No se encontró un alojamiento sin favorito previo.")
    record_id = ObjectId()
    invalid_id = ObjectId()
    duplicate_id = ObjectId()
    marker = f"MAI-01-A prueba {uuid4().hex}"
    record = {"_id": record_id, **favorite_document(listing_id, marker)}
    owned = {"_id": {"$in": [record_id, duplicate_id, invalid_id]}, "listing_id": listing_id}
    try:
        result = favorites.insert_one(record)
        assert result.inserted_id == record_id
        assert favorites.find_one({"_id": record_id})["notes"] == marker
        with pytest.raises(DuplicateKeyError):
            favorites.insert_one({**record, "_id": duplicate_id})
        with pytest.raises(OperationFailure) as error:
            favorites.insert_one({**record, "_id": invalid_id, "notes": 42})
        assert error.value.code == 121 or "validation" in str(error.value).lower()
        updated_at = datetime.now(timezone.utc) + timedelta(seconds=1)
        result = favorites.update_one(
            {"_id": record_id, "listing_id": listing_id},
            {"$set": {"notes": marker + " actualizado", "updated_at": updated_at}},
        )
        assert result.modified_count == 1
        updated = favorites.find_one({"_id": record_id})
        assert updated["notes"].endswith(" actualizado")
        assert updated["updated_at"] > updated["created_at"]
    finally:
        favorites.delete_many(owned)
        assert favorites.count_documents(owned) == 0
