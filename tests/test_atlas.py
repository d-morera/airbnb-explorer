"""Opt-in real Atlas checks. Only documents owned by this test are removed."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from bson import Decimal128, ObjectId
from pymongo.errors import DuplicateKeyError, OperationFailure

from app import saved_listings
from app.config import MongoSettings
from app.db import FAVORITES, LISTINGS, Mongo
from app.favorites import NOTES_LIMIT, ListingNotFound, ensure_resources, require_listing
from app.listings import ListingFilters, filter_options, get_listing, nearby_listings, search_listings
from app.market import analyze_market
from scripts.audit_db import image_formats
from tests.atlas_support import (
    MAX_CANDIDATES, OwnedFavoriteWrites, TestFavorites, atlas_operation, suppress_pymongo_logs,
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


@atlas_operation("Comprobar el explorador y el detalle")
def test_explorer_and_detail(mongo):
    db = mongo.database
    assert search_listings(db, page_size=1)["total"] == db[LISTINGS].count_documents({})
    options = filter_options(db, country="ES")
    assert "ES" in options["countries"] and "Barcelona" in options["markets"]
    real_markets = db[LISTINGS].distinct("address.market", {"address.country_code": "ES"})
    assert set(options["markets"]) == {market for market in real_markets if market}
    assert "Wifi" in options["amenities"] and options["room_types"] and options["property_types"]

    filters = ListingFilters(country="ES", market="Barcelona", min_capacity=2,
                             min_price="50", max_price="150", amenities=("Wifi", "Kitchen"))
    first = search_listings(db, filters, sort="price_asc", page_size=5)
    second = search_listings(db, filters, sort="price_asc", page_size=5, page=2)
    assert first["total"] == second["total"] >= 10
    cards = first["items"] + second["items"]
    keys = [(row["price"].to_decimal(), row["_id"]) for row in cards]
    assert keys == sorted(set(keys))
    for row in cards:
        assert row["address"]["market"] == "Barcelona"
        assert isinstance(row["price"], Decimal128)
        assert 50 <= row["price"].to_decimal() <= 150 and row["accommodates"] >= 2
    assert db[LISTINGS].count_documents({
        "_id": {"$in": [row["_id"] for row in cards]},
        "amenities": {"$all": ["Wifi", "Kitchen"]},
    }) == len(cards)
    assert search_listings(db, ListingFilters(country="UNKNOWN"))["items"] == []
    assert search_listings(db, filters, page=first["total"] + 1)["items"] == []
    for sort, key in (
        ("rating", lambda row: row["review_scores"]["review_scores_rating"]),
        ("reviews", lambda row: row["number_of_reviews"]),
    ):
        ranked = search_listings(db, sort=sort, page_size=5)["items"]
        rank_keys = [(-key(row), row["_id"]) for row in ranked]
        assert rank_keys == sorted(rank_keys)

    source = db[LISTINGS].find_one({"reviews.1": {"$exists": True}}, {"_id": 1})
    detail = get_listing(db, source["_id"], review_page=2, review_page_size=1)
    stored_count = detail.get("stored_review_count", 0) if detail else 0
    page_count = len(detail.get("reviews", [])) if detail else 0
    has_photo = bool(detail and detail.get("photo_urls") and detail["photo_urls"][0].startswith("https://"))
    has_metadata = bool(detail and {"number_of_reviews", "is_favorite"} <= detail.keys())
    distant_page = get_listing(db, source["_id"], review_page=1000)
    distant_count = len(distant_page.get("reviews", [])) if distant_page else -1
    assert stored_count >= 2
    assert page_count == 1
    assert has_photo
    assert has_metadata
    assert distant_count == 0
    assert get_listing(db, "MAI-02-missing-" + uuid4().hex) is None


@atlas_operation("Comprobar proximidad e indicadores en Atlas")
def test_nearby_and_market(mongo):
    db = mongo.database
    filters = ListingFilters(country="ES", market="Barcelona")
    near = nearby_listings(db, 2.17, 41.39, 3, filters, limit=5)
    distances = [row["distance_m"] for row in near]
    assert len(distances) == 5 and distances == sorted(distances)
    assert all(0 <= distance <= 3000 for distance in distances)
    assert all(row["address"]["market"] == "Barcelona" for row in near)

    global_report = analyze_market(db)
    global_summary = global_report["summary"]
    assert global_summary["count"] == 5555 and global_summary["rated_count"] == 4081
    assert 20 <= global_summary["average_rating"] <= 100
    assert sum(row["count"] for row in global_report["ratings"]) == global_summary["rated_count"]
    assert sum(row["count"] for row in global_report["markets"]) == global_summary["count"]
    assert global_report["amenities"] and global_report["market_comparisons"]
    assert global_report["price_scope"] is None and "prices" not in global_report
    scoped = analyze_market(db, filters)
    summary = scoped["summary"]
    assert summary["count"] == db[LISTINGS].count_documents(
        {"address.country_code": "ES", "address.market": "Barcelona"})
    assert summary["min_price"].to_decimal() <= summary["average_price"].to_decimal()
    assert summary["average_price"].to_decimal() <= summary["max_price"].to_decimal()
    assert sum(row["count"] for row in scoped["prices"]) == summary["count"]
    assert sum(row["count"] for row in scoped["property_prices"]) == summary["count"]
    assert analyze_market(db, ListingFilters(country="UNKNOWN"))["summary"]["average_rating"] is None


@atlas_operation("Comprobar el CRUD funcional de favoritos")
def test_saved_listings_service(mongo, run, make_run, monkeypatch):
    db = mongo.database
    listing_id = candidate_ids(db)[0]
    build = saved_listings.favorite_document

    def track_attempt(reference, notes):
        document = build(reference, notes)
        if notes.startswith(run.marker):
            document["_id"] = ObjectId()
            run.attempted_ids.append(document["_id"])
        return document

    monkeypatch.setattr(saved_listings, "favorite_document", track_attempt)
    favorite = saved_listings.save_favorite(db, listing_id, run.marker)
    persisted = saved_listings.get_favorite(db, listing_id)
    assert persisted == favorite and favorite["_id"] in run.attempted_ids
    assert saved_listings.save_favorite(db, listing_id, run.marker + " ignored note") == persisted
    assert db[FAVORITES].count_documents({"listing_id": listing_id}) == 1
    plan = db.command("explain", {"find": FAVORITES, "filter": {"listing_id": listing_id},
                                   "limit": 1, "singleBatch": True}, verbosity="executionStats")
    assert "listing_id_unique" in repr(plan["queryPlanner"]["winningPlan"])
    assert plan["executionStats"]["totalDocsExamined"] == 1
    page = saved_listings.list_favorites(db)
    row = next(item for item in page["items"] if item["_id"] == favorite["_id"])
    assert row["listing"]["_id"] == listing_id
    is_favorite = get_listing(db, listing_id)["is_favorite"]
    assert is_favorite is True

    own_writes = {FAVORITES: OwnedFavoriteWrites(run, favorite["_id"])}
    edited = saved_listings.update_favorite(own_writes, listing_id, " " + run.marker + " edited ")
    assert edited["notes"] == run.marker + " edited"
    assert edited["created_at"] == favorite["created_at"]
    assert edited["updated_at"] >= favorite["updated_at"]
    assert saved_listings.delete_favorite(own_writes, listing_id) is True
    assert saved_listings.delete_favorite(own_writes, listing_id) is False
    assert saved_listings.get_favorite(db, listing_id) is None

    # A different client replaces the row under the same listing_id. Track it
    # separately so teardown can clean both synthetic records without touching others.
    replacement = make_run().claim([listing_id])
    before = saved_listings.get_favorite(db, listing_id)
    assert before["_id"] == replacement["_id"] != favorite["_id"]
    assert saved_listings.update_favorite(own_writes, listing_id, run.marker + " stale") is None
    assert saved_listings.delete_favorite(own_writes, listing_id) is False
    assert saved_listings.get_favorite(db, listing_id) == before
    with pytest.raises(ListingNotFound):
        saved_listings.save_favorite(db, "MAI-02-missing-" + uuid4().hex)
