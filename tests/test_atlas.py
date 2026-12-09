"""Opt-in real Atlas checks. Only documents owned by this test are removed."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from pymongo.errors import DuplicateKeyError, OperationFailure

from app.config import MongoSettings
from app.db import FAVORITES, LISTINGS, Mongo
from app.favorites import NOTES_LIMIT, ListingNotFound, ensure_resources, require_listing
from tests.atlas_support import (
    MAX_CANDIDATES, TestFavorites, verify_connection, verify_settings,
)


pytestmark = [
    pytest.mark.atlas,
    pytest.mark.skipif(os.environ.get("AIRBNB_TEST_ATLAS") != "1", reason="Atlas opt-in"),
]


@pytest.fixture(scope="module")
def mongo():
    settings = MongoSettings.from_env()
    verify_settings(settings)
    with Mongo(settings) as connection:
        verify_connection(connection)
        yield connection


@pytest.fixture
def run(mongo):
    owner = TestFavorites(mongo.database[FAVORITES])
    try:
        yield owner
    finally:
        owner.cleanup()


def candidate_ids(database):
    existing = database[FAVORITES].distinct("listing_id")
    listings = database[LISTINGS].find({"_id": {"$nin": existing}}, {"_id": 1})
    return [row["_id"] for row in listings.sort("_id", 1).limit(MAX_CANDIDATES)]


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


def test_isolated_favorite_lifecycle(mongo, run):
    database = mongo.database
    ensure_resources(database)
    record = run.claim(candidate_ids(database))
    record_id = record["_id"]
    listing_id = record["listing_id"]
    favorites = run.collection
    content = {key: value for key, value in record.items() if key != "_id"}
    assert favorites.find_one({"_id": record_id})["notes"] == run.marker
    with pytest.raises(DuplicateKeyError):
        run.insert(content)
    with pytest.raises(OperationFailure) as error:
        run.insert({**content, "listing_id": listing_id + "x",
                    "notes": run.marker + "x" * NOTES_LIMIT})
    assert error.value.code == 121 or "validation" in str(error.value).lower()
    updated_at = datetime.now(timezone.utc) + timedelta(seconds=1)
    result = favorites.update_one(
        {"_id": record_id, "listing_id": listing_id, "notes": run.marker},
        {"$set": {"notes": run.marker + " actualizado", "updated_at": updated_at}},
    )
    assert result.modified_count == 1
    updated = favorites.find_one({"_id": record_id})
    assert updated["notes"].endswith(" actualizado")
    assert updated["updated_at"] > updated["created_at"]


def test_concurrent_claims_use_separate_documents(mongo):
    database = mongo.database
    ensure_resources(database)
    candidates = candidate_ids(database)
    barrier = Barrier(2)
    owners = [TestFavorites(database[FAVORITES]), TestFavorites(database[FAVORITES])]

    def claim(owner):
        barrier.wait(timeout=10)
        return owner.claim(candidates)

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = pool.map(claim, owners)
        assert first["listing_id"] != second["listing_id"]
        # The first claimant keeps the first free reference until both finish.
        assert sum(len(owner.attempted_ids) for owner in owners) >= 3
    finally:
        try:
            owners[0].cleanup()
        finally:
            owners[1].cleanup()


@pytest.mark.parametrize("suffix", ["\n", "\r", "\u00a0"])
def test_bson_validator_rejects_trailing_whitespace(mongo, run, suffix):
    listing_id = candidate_ids(mongo.database)[0]
    now = datetime.now(timezone.utc)
    with pytest.raises(OperationFailure) as error:
        run.insert({"listing_id": listing_id + suffix, "notes": run.marker,
                    "created_at": now, "updated_at": now})
    assert error.value.code == 121 or "validation" in str(error.value).lower()


def test_reference_must_exist(mongo):
    known = candidate_ids(mongo.database)[0]
    require_listing(mongo.database, known)
    with pytest.raises(ListingNotFound):
        require_listing(mongo.database, "MAI-01-B-missing-" + uuid4().hex)
