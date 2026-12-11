"""Read-side queries for the explorer, nearby listings and listing detail."""

import re
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, DecimalException
from urllib.parse import urlsplit

from bson import Decimal128

from app.db import FAVORITES, LISTINGS
from app.favorites import validate_listing_id


COUNTRY = "address.country_code"
MARKET = "address.market"
RATING = "review_scores.review_scores_rating"
LOCATION = "address.location"
PHOTO_FIELDS = ("picture_url", "xl_picture_url", "medium_url", "thumbnail_url")
CARD_FIELDS = {
    key: 1 for key in (
        "_id", "name", *(f"images.{field}" for field in PHOTO_FIELDS), COUNTRY, MARKET, LOCATION,
        "property_type", "room_type", "accommodates", "bedrooms", "beds",
        "bathrooms", "price", RATING, "number_of_reviews",
    )
}
SORT_FIELDS = {
    "id": [("_id", 1)],
    "price_asc": [("price", 1), ("_id", 1)],
    "price_desc": [("price", -1), ("_id", -1)],
    "rating": [(RATING, -1), ("_id", 1)],
    "reviews": [("number_of_reviews", -1), ("_id", 1)],
}


class ListingInputError(ValueError):
    """A query validation failure with a reason safe to map to user feedback."""

    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


def _text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 200 or "\0" in value:
        raise ValueError("Expected text of 1 to 200 characters.")
    return value


def _number(value, minimum, maximum):
    if type(value) not in (int, float) or not minimum <= value <= maximum:
        raise ValueError(f"Expected a number between {minimum} and {maximum}.")
    return value


def bounded_int(value, minimum, maximum):
    if type(value) is not int:
        raise ValueError("Expected an integer.")
    return _number(value, minimum, maximum)


def _decimal128(value):
    if isinstance(value, str):
        value = _text(value).strip()
    elif not isinstance(value, (Decimal, Decimal128)) and type(value) is not int:
        raise ValueError("Expected an exact decimal amount.")
    try:
        result = value if isinstance(value, Decimal128) else Decimal128(Decimal(value))
    except (DecimalException, ValueError):
        raise ValueError("Expected an exact decimal amount.") from None
    if not result.to_decimal().is_finite() or result.to_decimal() < 0:
        raise ValueError("Expected a finite nonnegative amount.")
    return result


@dataclass(frozen=True)
class ListingFilters:
    text: str | None = None
    country: str | None = None
    market: str | None = None
    property_type: str | None = None
    room_type: str | None = None
    min_capacity: int | None = None
    min_bedrooms: int | None = None
    min_beds: int | None = None
    min_bathrooms: str | Decimal | Decimal128 | int | None = None
    min_price: str | Decimal | Decimal128 | int | None = None
    max_price: str | Decimal | Decimal128 | int | None = None
    min_rating: int | None = None
    amenities: tuple[str, ...] = ()
    stored_review_since: datetime | None = None


def has_price_scope(query):
    return COUNTRY in query and MARKET in query


def listing_filter(filters):
    query = {}
    for field, value in (
        (COUNTRY, filters.country), (MARKET, filters.market),
        ("property_type", filters.property_type), ("room_type", filters.room_type),
    ):
        if value is not None:
            query[field] = _text(value)
    if filters.text is not None:
        literal = {"$regex": re.escape(_text(filters.text).strip()), "$options": "i"}
        query["$or"] = [{"name": literal}, {"description": literal}]
    for field, value, ceiling in (
        ("accommodates", filters.min_capacity, 2**31 - 1),
        ("bedrooms", filters.min_bedrooms, 2**31 - 1),
        ("beds", filters.min_beds, 2**31 - 1),
        (RATING, filters.min_rating, 100),
    ):
        if value is not None:
            query[field] = {"$gte": bounded_int(value, 0, ceiling)}
    if filters.min_bathrooms is not None:
        query["bathrooms"] = {"$gte": _decimal128(filters.min_bathrooms)}
    if filters.min_price is not None or filters.max_price is not None:
        if not has_price_scope(query):
            raise ListingInputError("price_scope", "Price filters require both country and market.")
        price = {}
        try:
            if filters.min_price is not None:
                price["$gte"] = _decimal128(filters.min_price)
            if filters.max_price is not None:
                price["$lte"] = _decimal128(filters.max_price)
        except ValueError:
            raise ListingInputError("price_format", "Expected finite nonnegative price bounds.") from None
        if len(price) == 2 and price["$gte"].to_decimal() > price["$lte"].to_decimal():
            raise ListingInputError("price_range", "Minimum price exceeds maximum price.")
        query["price"] = price
    if not isinstance(filters.amenities, (list, tuple)) or len(filters.amenities) > 30:
        raise ValueError("Expected a list of up to 30 amenities.")
    if filters.amenities:
        query["amenities"] = {"$all": list(dict.fromkeys(map(_text, filters.amenities)))}
    if filters.stored_review_since is not None:
        date = filters.stored_review_since
        if not isinstance(date, datetime) or date.utcoffset() is None:
            raise ValueError("Expected a timezone-aware review date.")
        # BSON stores UTC milliseconds. Ceiling preserves an inclusive lower bound.
        try:
            date = date.astimezone(timezone.utc)
            date += timedelta(microseconds=-date.microsecond % 1000)
        except OverflowError:
            raise ValueError("Review date is outside the supported range.") from None
        query["reviews"] = {"$elemMatch": {"date": {"$gte": date}}}
    return query


def listing_sort(sort):
    if not isinstance(sort, str) or sort not in SORT_FIELDS:
        raise ListingInputError("sort", "Unknown sort order.")
    return SORT_FIELDS[sort]


def search_listings(database, filters=ListingFilters(), *, sort="id", page=1, page_size=20):
    """Return items, total, page and page_size. Pages are one-based."""
    bounded_int(page, 1, 2**31 - 1)
    bounded_int(page_size, 1, 100)
    query = listing_filter(filters)
    order = listing_sort(sort)
    collection = database[LISTINGS]
    total = collection.count_documents(query)
    items = list(collection.find(query, CARD_FIELDS).sort(order)
                 .skip((page - 1) * page_size).limit(page_size)) if total else []
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def filter_options(database, *, country=None):
    """Return real sorted options. Country narrows the available markets."""
    collection = database[LISTINGS]
    markets = {} if country is None else {COUNTRY: _text(country)}
    return {key: sorted({value for value in collection.distinct(field, query)
                         if isinstance(value, str) and value.strip()}, key=lambda v: (v.casefold(), v))
            for key, field, query in (
                ("countries", COUNTRY, {}), ("markets", MARKET, markets),
                ("property_types", "property_type", {}), ("room_types", "room_type", {}),
                ("amenities", "amenities", {}),
            )}


def nearby_pipeline(longitude, latitude, radius_km, filters, limit):
    try:
        _number(longitude, -180, 180)
        _number(latitude, -90, 90)
    except ValueError:
        raise ListingInputError("coordinates", "Coordinates are outside the allowed bounds.") from None
    if type(radius_km) not in (int, float) or not 0 < radius_km <= sys.float_info.max / 1000:
        raise ListingInputError("radius", "Expected a positive radius representable in metres.")
    radius_m = radius_km * 1000.0
    bounded_int(limit, 1, 100)
    return [
        {"$geoNear": {
            "near": {"type": "Point", "coordinates": [longitude, latitude]},
            "key": LOCATION, "spherical": True, "maxDistance": radius_m,
            "distanceField": "distance_m", "query": listing_filter(filters),
        }},
        {"$sort": {"distance_m": 1, "_id": 1}},
        {"$limit": limit},
        {"$project": {**CARD_FIELDS, "distance_m": 1}},
    ]


def nearby_listings(database, longitude, latitude, radius_km, filters=ListingFilters(), *, limit=20):
    """Return up to limit cards ordered by distance_m from a GeoJSON point."""
    return list(database[LISTINGS].aggregate(nearby_pipeline(longitude, latitude, radius_km, filters, limit)))


def _https_url(value):
    if not isinstance(value, str) or not value.startswith("https://"):
        return False
    try:
        parsed = urlsplit(value)
        return bool(parsed.hostname) and parsed.username is None and not any(map(str.isspace, value))
    except ValueError:
        return False


DETAIL_FIELDS = {
    **{key: value for key, value in CARD_FIELDS.items()
       if not key.startswith("images.") and key != RATING},
    "description": 1, "summary": 1, "images": 1, "amenities": 1,
    "host.host_name": 1, "host.host_about": 1, "host.host_is_superhost": 1,
    "host.host_response_rate": 1, "address.country": 1, "address.suburb": 1,
    "address.street": 1, "review_scores": 1,
}
STORED_REVIEWS = {"$cond": [{"$isArray": "$reviews"}, "$reviews", []]}


def detail_pipeline(listing_id, review_page, review_page_size):
    validate_listing_id(listing_id)
    bounded_int(review_page, 1, 2**31 - 1)
    bounded_int(review_page_size, 1, 50)
    offset = (review_page - 1) * review_page_size
    # Clamp to the array length so MongoDB's $slice always gets an int32.
    return [
        {"$match": {"_id": listing_id}},
        {"$project": {
            **DETAIL_FIELDS,
            "stored_review_count": {"$size": STORED_REVIEWS},
            "reviews": {"$map": {
                "input": {"$slice": [STORED_REVIEWS,
                                    {"$min": [offset, {"$size": STORED_REVIEWS}]}, review_page_size]},
                "as": "review",
                "in": {"date": "$$review.date", "comments": "$$review.comments"},
            }},
        }},
    ]


def get_listing(database, listing_id, *, review_page=1, review_page_size=10):
    """Return projected detail (BSON values preserved), or None for a missing ID."""
    pipeline = detail_pipeline(listing_id, review_page, review_page_size)
    with database[LISTINGS].aggregate(pipeline) as cursor:
        listing = next(cursor, None)
    if listing is None:
        return None
    images = listing.pop("images", {}) or {}
    listing["photo_urls"] = list(dict.fromkeys(
        value for value in images.values() if _https_url(value)
    ))
    listing["is_favorite"] = database[FAVORITES].find_one({"listing_id": listing_id}, {"_id": 1}) is not None
    return listing
