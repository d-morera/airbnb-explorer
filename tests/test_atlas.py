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
from scripts.audit_db import image_formats
from tests.atlas_support import (
    MAX_CANDIDATES, TestFavorites, atlas_operation, suppress_pymongo_logs,
    verify_connection, verify_settings,
)


pytestmark = [
    pytest.mark.atlas,
    pytest.mark.skipif(os.environ.get("AIRBNB_TEST_ATLAS") != "1", reason="Atlas opt-in"),
]


@pytest.fixture(scope="module")
def mongo():
    settings = MongoSettings.from_env()
    verify_settings(settings)
    with suppress_pymongo_logs():
        with atlas_operation("Gestionar sesión de pruebas Atlas"), Mongo(settings) as connection:
            verify_connection(connection)
            yield connection


@pytest.fixture
def make_run(mongo, request):
    def make():
        with atlas_operation("Preparar favoritos de prueba"):
            owner = TestFavorites(mongo.database[FAVORITES])
        # Each cleanup runs in pytest teardown, separate from the test failure.
        request.addfinalizer(owner.cleanup)
        return owner

    return make


@pytest.fixture
def run(make_run):
    return make_run()


@atlas_operation("Leer candidatos para favoritos")
def candidate_ids(database):
    existing = database[FAVORITES].distinct("listing_id")
    listings = database[LISTINGS].find({"_id": {"$nin": existing}}, {"_id": 1})
    return [row["_id"] for row in listings.sort("_id", 1).limit(MAX_CANDIDATES)]


@atlas_operation("Leer un alojamiento en Atlas")
def test_ping_and_read_real_listing(mongo):
    mongo.ping()
    listing = mongo.database[LISTINGS].find_one({}, {"_id": 1, "price": 1})
    assert listing is not None
    assert isinstance(listing["_id"], str)


@atlas_operation("Verificar inicialización idempotente en Atlas")
def test_initialization_is_idempotent(mongo):
    database = mongo.database
    ensure_resources(database)
    before = database[FAVORITES].index_information()
    ensure_resources(database)
    assert database[FAVORITES].index_information() == before


@atlas_operation("Comprobar el ciclo de vida de un favorito")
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
    if error.value.code != 121 and "validation" not in str(error.value).lower():
        raise error.value
    updated_at = datetime.now(timezone.utc) + timedelta(seconds=1)
    result = favorites.update_one(
        {"_id": record_id, "listing_id": listing_id, "notes": run.marker},
        {"$set": {"notes": run.marker + " actualizado", "updated_at": updated_at}},
    )
    assert result.modified_count == 1
    updated = favorites.find_one({"_id": record_id})
    assert updated["notes"].endswith(" actualizado")
    assert updated["updated_at"] > updated["created_at"]


@atlas_operation("Reservar favoritos concurrentes")
def test_concurrent_claims_use_separate_documents(mongo, make_run):
    database = mongo.database
    ensure_resources(database)
    candidates = candidate_ids(database)
    barrier = Barrier(2)
    owners = [make_run(), make_run()]

    def claim(owner):
        barrier.wait(timeout=10)
        return owner.claim(candidates)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(claim, owners)
    assert first["listing_id"] != second["listing_id"]
    # The first claimant keeps the first free reference until both finish.
    assert sum(len(owner.attempted_ids) for owner in owners) >= 3


@pytest.mark.parametrize("suffix", ["\n", "\r", "\u00a0"])
@atlas_operation("Comprobar el validador real de favoritos")
def test_bson_validator_rejects_trailing_whitespace(mongo, run, suffix):
    listing_id = candidate_ids(mongo.database)[0]
    now = datetime.now(timezone.utc)
    with pytest.raises(OperationFailure) as error:
        run.insert({"listing_id": listing_id + suffix, "notes": run.marker,
                    "created_at": now, "updated_at": now})
    if error.value.code != 121 and "validation" not in str(error.value).lower():
        raise error.value


@atlas_operation("Verificar referencias a alojamientos")
def test_reference_must_exist(mongo):
    known = candidate_ids(mongo.database)[0]
    require_listing(mongo.database, known)
    with pytest.raises(ListingNotFound):
        require_listing(mongo.database, "MAI-01-B-missing-" + uuid4().hex)



@atlas_operation("Auditar formatos de imagen sintéticos")
def test_image_audit_rejects_non_scalar_urls(mongo):
    documents = [
        {"images": {"picture_url": value}}
        for value in ("https://example.test/a", "http://example.test/a", "", None, 42,
                      ["https://example.test/a"], [])
    ] + [{}]

    class SyntheticCollection:
        def aggregate(self, pipeline, **options):
            return mongo.database[LISTINGS].aggregate([
                {"$limit": 1},
                {"$project": {"_id": 0, "fixtures": {"$literal": documents}}},
                {"$unwind": "$fixtures"},
                {"$replaceWith": "$fixtures"},
                *pipeline,
            ], **options)

    assert image_formats(SyntheticCollection()) == [
        {"_id": {"field": "images.picture_url", "scheme": "http"}, "count": 1},
        {"_id": {"field": "images.picture_url", "scheme": "https"}, "count": 1},
    ]
