"""Single-user favorite operations using the existing persistence contract."""

from datetime import datetime, timezone

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.db import FAVORITES, LISTINGS
from app.favorites import favorite_document, require_listing, validate_listing_id
from app.listings import CARD_FIELDS, bounded_int


def save_favorite(database, listing_id, notes=""):
    """Save once per listing and return the persisted document."""
    document = favorite_document(listing_id, notes)
    require_listing(database, listing_id)
    collection = database[FAVORITES]
    # The unique index arbitrates concurrent saves. An existing row keeps its
    # annotations and BSON timestamps.
    try:
        inserted = collection.insert_one(document)
    except DuplicateKeyError as error:
        if (error.details or {}).get("keyPattern") != {"listing_id": 1}:
            raise
        existing = get_favorite(database, listing_id)
        if existing is None:
            raise
        return existing
    # Insert dates are millisecond BSON values. Return the same precision as
    # subsequent reads without issuing a second query.
    now = document["created_at"]
    timestamp = now.replace(microsecond=now.microsecond // 1000 * 1000)
    return {**document, "_id": inserted.inserted_id, "created_at": timestamp, "updated_at": timestamp}


def get_favorite(database, listing_id):
    """Return a favorite by the original listing ID or None."""
    validate_listing_id(listing_id)
    return database[FAVORITES].find_one({"listing_id": listing_id})


def list_favorites(database, *, page=1, page_size=20):
    """Return paginated favorite rows with a listing card or None for an orphan."""
    bounded_int(page, 1, 2**31 - 1)
    bounded_int(page_size, 1, 100)
    collection = database[FAVORITES]
    total = collection.count_documents({})
    items = list(collection.aggregate([
        {"$sort": {"created_at": -1, "_id": -1}},
        {"$skip": (page - 1) * page_size},
        {"$limit": page_size},
        {"$lookup": {"from": LISTINGS, "localField": "listing_id", "foreignField": "_id",
                     "pipeline": [{"$project": CARD_FIELDS}], "as": "listing"}},
        {"$set": {"listing": {"$ifNull": [{"$first": "$listing"}, None]}}},
    ])) if total else []
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def update_favorite(database, listing_id, notes):
    """Replace the annotation and return the updated row, or None."""
    note = favorite_document(listing_id, notes)["notes"]
    return database[FAVORITES].find_one_and_update(
        {"listing_id": listing_id},
        {"$set": {"notes": note}, "$max": {"updated_at": datetime.now(timezone.utc)}},
        return_document=ReturnDocument.AFTER,
    )


def delete_favorite(database, listing_id):
    """Return True only when a favorite was removed."""
    validate_listing_id(listing_id)
    return database[FAVORITES].delete_one({"listing_id": listing_id}).deleted_count == 1
