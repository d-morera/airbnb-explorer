"""Full-collection Atlas audit. Only aggregates and metadata leave the server."""

import sys
from datetime import datetime, timezone

from bson import json_util
from pymongo.errors import PyMongoError

from app.config import ConfigurationError, MongoSettings
from app.db import LISTINGS, DatabaseUnavailable, Mongo
from app.favorites import LISTING_ID_PATTERN


FIELDS = (
    "_id", "name", "summary", "description", "property_type", "room_type",
    "accommodates", "bedrooms", "beds", "bathrooms", "price", "currency",
    "address", "address.country", "address.country_code", "address.market",
    "address.location", "address.location.type", "address.location.coordinates",
    "amenities", "host", "host.host_is_superhost", "availability",
    "availability.availability_30", "availability.availability_60",
    "availability.availability_90", "availability.availability_365",
    "images", "images.picture_url", "images.thumbnail_url", "images.medium_url",
    "images.xl_picture_url", "number_of_reviews", "review_scores",
    "review_scores.review_scores_rating", "reviews", "last_scraped",
    "calendar_last_scraped", "first_review", "last_review",
)


def field_profiles(collection):
    rows = [
        {"field": field, "type": {"$type": "$" + field}, "value": "$" + field}
        for field in FIELDS
    ]
    return list(collection.aggregate([
        {"$project": {"_id": 0, "rows": rows}},
        {"$unwind": "$rows"},
        {"$group": {
            "_id": {"field": "$rows.field", "bson_type": "$rows.type"},
            "count": {"$sum": 1},
            "empty_string": {"$sum": {"$cond": [{"$eq": ["$rows.value", ""]}, 1, 0]}},
            "empty_array": {"$sum": {"$cond": [{"$eq": ["$rows.value", []]}, 1, 0]}},
            "numeric_zero": {"$sum": {"$cond": [{"$eq": ["$rows.value", 0]}, 1, 0]}},
        }},
        {"$sort": {"_id.field": 1, "_id.bson_type": 1}},
    ], maxTimeMS=30000))


def root_inventory(collection):
    return list(collection.aggregate([
        {"$project": {"_id": 0, "entry": {"$objectToArray": "$$ROOT"}}},
        {"$unwind": "$entry"},
        {"$group": {
            "_id": {"field": "$entry.k", "bson_type": {"$type": "$entry.v"}},
            "count": {"$sum": 1},
        }},
        {"$sort": {"_id.field": 1, "_id.bson_type": 1}},
    ], maxTimeMS=30000))


def geo_profile(collection):
    return list(collection.aggregate([
        {"$project": {
            "_id": 0, "geometry_type": {"$type": "$address.location"},
            "is_point": {"$eq": ["$address.location.type", "Point"]},
            "coordinates": {"$cond": [
                {"$isArray": "$address.location.coordinates"},
                "$address.location.coordinates", [],
            ]},
        }},
        {"$set": {
            "longitude": {"$arrayElemAt": ["$coordinates", 0]},
            "latitude": {"$arrayElemAt": ["$coordinates", 1]},
        }},
        {"$set": {"valid_point": {"$and": [
            "$is_point", {"$eq": [{"$size": "$coordinates"}, 2]},
            {"$isNumber": "$latitude"}, {"$isNumber": "$longitude"},
            {"$gte": ["$longitude", -180]}, {"$lte": ["$longitude", 180]},
            {"$gte": ["$latitude", -90]}, {"$lte": ["$latitude", 90]},
        ]}}},
        {"$group": {
            "_id": {"geometry_type": "$geometry_type", "valid_point": "$valid_point"},
            "count": {"$sum": 1},
            "longitude_min": {"$min": {"$cond": ["$valid_point", "$longitude", None]}},
            "longitude_max": {"$max": {"$cond": ["$valid_point", "$longitude", None]}},
            "latitude_min": {"$min": {"$cond": ["$valid_point", "$latitude", None]}},
            "latitude_max": {"$max": {"$cond": ["$valid_point", "$latitude", None]}},
        }},
        {"$sort": {"_id.geometry_type": 1, "_id.valid_point": 1}},
    ], maxTimeMS=30000))


def image_formats(collection):
    fields = [field for field in FIELDS if field.startswith("images.")]
    return list(collection.aggregate([
        {"$project": {"_id": 0, "rows": [
            {"field": field, "value": "$" + field} for field in fields
        ]}},
        {"$unwind": "$rows"},
        {"$match": {"$expr": {"$and": [
            {"$eq": [{"$type": "$rows.value"}, "string"]},
            {"$ne": ["$rows.value", ""]},
        ]}}},
        {"$set": {"scheme": {"$switch": {
            "branches": [
                {"case": {"$regexMatch": {"input": "$rows.value", "regex": "^https://", "options": "i"}},
                 "then": "https"},
                {"case": {"$regexMatch": {"input": "$rows.value", "regex": "^http://", "options": "i"}},
                 "then": "http"},
            ],
            "default": "other",
        }}}},
        {"$group": {"_id": {"field": "$rows.field", "scheme": "$scheme"}, "count": {"$sum": 1}}},
        {"$sort": {"_id.field": 1, "_id.scheme": 1}},
    ], maxTimeMS=30000))


def ranges(collection, fields, accepted_types):
    groups = {"_id": None}
    projection = {"_id": 0}
    for field in fields:
        key = field.replace(".", "__")
        projection[key] = {"$cond": [
            {"$in": [{"$type": "$" + field}, accepted_types]}, "$" + field, None,
        ]}
        groups[key] = {"$min": "$" + key}
        groups[key + "_max"] = {"$max": "$" + key}
    result = next(collection.aggregate([
        {"$project": projection}, {"$group": groups}, {"$unset": "_id"},
    ], maxTimeMS=30000), {})
    return {field: {
        "min": result.get(field.replace(".", "__")),
        "max": result.get(field.replace(".", "__") + "_max"),
    } for field in fields}


def market_profiles(collection):
    return list(collection.aggregate([
        {"$group": {
            "_id": {"country": "$address.country", "market": "$address.market"},
            "count": {"$sum": 1},
            "price_coverage": {"$sum": {"$cond": [{"$isNumber": "$price"}, 1, 0]}},
            "price_min": {"$min": {"$cond": [{"$isNumber": "$price"}, "$price", None]}},
            "price_max": {"$max": {"$cond": [{"$isNumber": "$price"}, "$price", None]}},
        }},
        {"$sort": {"_id.country": 1, "_id.market": 1}},
    ], maxTimeMS=30000))


def document_sizes(collection):
    return next(collection.aggregate([
        {"$project": {"_id": 0, "bytes": {"$bsonSize": "$$ROOT"}}},
        {"$facet": {
            "summary": [{"$group": {
                "_id": None, "minimum": {"$min": "$bytes"}, "maximum": {"$max": "$bytes"},
                "mean": {"$avg": "$bytes"}, "total": {"$sum": "$bytes"},
            }}, {"$unset": "_id"}],
            "distribution": [{"$bucket": {
                "groupBy": "$bytes", "boundaries": [0, 4096, 8192, 16384, 32768, 65536, 131072],
                "default": "131072+",
            }}],
        }},
    ], maxTimeMS=30000), {})


def consistency(collection):
    return next(collection.aggregate([
        {"$project": {
            "_id": 0,
            "reviews_mismatch": {"$cond": [
                {"$isArray": "$reviews"},
                {"$ne": [{"$size": "$reviews"}, "$number_of_reviews"]},
                False,
            ]},
            "chronology_mismatch": {"$and": [
                {"$eq": [{"$type": "$first_review"}, "date"]},
                {"$eq": [{"$type": "$last_review"}, "date"]},
                {"$gt": ["$first_review", "$last_review"]},
            ]},
            "invalid_id": {"$cond": [
                {"$eq": [{"$type": "$_id"}, "string"]},
                {"$not": [{"$regexMatch": {"input": "$_id", "regex": LISTING_ID_PATTERN}}]},
                True,
            ]},
            "non_string_amenities": {"$cond": [
                {"$isArray": "$amenities"},
                {"$anyElementTrue": [{"$map": {
                    "input": "$amenities", "as": "member",
                    "in": {"$ne": [{"$type": "$$member"}, "string"]},
                }}]},
                True,
            ]},
            "non_object_reviews": {"$cond": [
                {"$isArray": "$reviews"},
                {"$anyElementTrue": [{"$map": {
                    "input": "$reviews", "as": "member",
                    "in": {"$ne": [{"$type": "$$member"}, "object"]},
                }}]},
                True,
            ]},
            "currency_fields": {"$or": [
                {"$ne": [{"$type": "$currency"}, "missing"]},
                {"$ne": [{"$type": "$address.currency"}, "missing"]},
            ]},
        }},
        {"$group": {
            "_id": None,
            "review_array_vs_declared": {"$sum": {"$cond": ["$reviews_mismatch", 1, 0]}},
            "first_review_after_last_review": {"$sum": {"$cond": ["$chronology_mismatch", 1, 0]}},
            "invalid_listing_id": {"$sum": {"$cond": ["$invalid_id", 1, 0]}},
            "documents_with_non_string_amenities": {"$sum": {"$cond": ["$non_string_amenities", 1, 0]}},
            "documents_with_non_object_reviews": {"$sum": {"$cond": ["$non_object_reviews", 1, 0]}},
            "explicit_currency_fields": {"$sum": {"$cond": ["$currency_fields", 1, 0]}},
        }},
        {"$unset": "_id"},
    ], maxTimeMS=30000), {})


def storage_stats(database, collection_name):
    """Keep only size and count fields from the diagnostic commands."""
    database_stats = database.command("dbStats")
    collection_stats = database.command("collStats", collection_name)
    return {
        "database": {key: database_stats[key] for key in
                     ("dataSize", "indexSize", "storageSize", "collections")
                     if key in database_stats},
        "collection": {key: collection_stats[key] for key in
                       ("size", "storageSize", "totalIndexSize", "count", "avgObjSize")
                       if key in collection_stats},
    }


def audit(database):
    collection = database[LISTINGS]
    collections = sorted(database.list_collection_names())
    if LISTINGS not in collections:
        raise ValueError("No se encontró la colección oficial.")
    count = collection.count_documents({}, maxTimeMS=30000)
    if not count:
        raise ValueError("La colección oficial está vacía.")
    indexes = collection.index_information()
    dates = ("last_scraped", "calendar_last_scraped", "first_review", "last_review")
    numerics = ("price", "accommodates", "bedrooms", "beds", "bathrooms",
                "number_of_reviews", "review_scores.review_scores_rating")
    return {
        "observed_at_utc": datetime.now(timezone.utc),
        "database": database.name,
        "collection": LISTINGS,
        "scope": "full_collection",
        "total_documents": count,
        "collections": collections,
        "indexes": indexes,
        "storage_bytes": storage_stats(database, LISTINGS),
        "root_inventory": root_inventory(collection),
        "fields": field_profiles(collection),
        "document_sizes_bytes": document_sizes(collection),
        "geo": geo_profile(collection),
        "image_schemes": image_formats(collection),
        "date_ranges": ranges(collection, dates, ["date"]),
        "numeric_ranges": ranges(collection, numerics, ["int", "long", "double", "decimal"]),
        "market_price_ranges_raw_units": market_profiles(collection),
        "consistency": consistency(collection),
    }


def main():
    try:
        with Mongo(MongoSettings.from_env()) as mongo:
            mongo.ping()
            report = audit(mongo.database)
    except (ConfigurationError, DatabaseUnavailable, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    except PyMongoError as error:
        print(f"Auditoría interrumpida ({type(error).__name__}, código {getattr(error, 'code', None)}).",
              file=sys.stderr)
        return 1
    print(json_util.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
