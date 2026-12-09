"""Server-side indicators and distributions for the historical sample."""

from bson import Decimal128

from app.db import LISTINGS
from app.listings import COUNTRY, MARKET, RATING, ListingFilters, has_price_scope, listing_filter


COUNTRY_MARKET = {"country": "$" + COUNTRY, "market": "$" + MARKET}
RATING_VALUE = {"$cond": [{"$isNumber": "$" + RATING}, "$" + RATING, None]}
PRICE_BOUNDS = [Decimal128(str(value)) for value in (0, 50, 100, 200, 500)]


def _count_by(key):
    return [{"$group": {"_id": key, "count": {"$sum": 1}}},
            {"$sort": {"count": -1, "_id": 1}}]


def market_pipeline(query):
    score_metrics = {
        "average_rating": {"$avg": RATING_VALUE},
        "rated_count": {"$sum": {"$cond": [{"$isNumber": "$" + RATING}, 1, 0]}},
    }
    capacity_metrics = {"average_capacity": {"$avg": "$accommodates"}, **score_metrics}
    price_metrics = {
        "average_price": {"$avg": "$price"},
        "min_price": {"$min": "$price"},
        "max_price": {"$max": "$price"},
    }
    scoped = has_price_scope(query)
    summary = {"_id": None, "count": {"$sum": 1}, **capacity_metrics}
    if scoped:
        summary.update(price_metrics)
    facets = {
        "summary": [{"$group": summary}, {"$project": {"_id": 0}}],
        "countries": _count_by("$" + COUNTRY),
        "markets": _count_by(COUNTRY_MARKET),
        "property_types": _count_by("$property_type"),
        "room_types": _count_by("$room_type"),
        "amenities": [
            {"$unwind": "$amenities"},
            {"$match": {"amenities": {"$type": "string", "$ne": ""}}},
            {"$group": {"_id": {"listing": "$_id", "amenity": "$amenities"}}},
            *_count_by("$_id.amenity"),
            {"$limit": 15},
        ],
        "ratings": [
            {"$match": {RATING: {"$type": "number"}}},
            {"$bucket": {"groupBy": "$" + RATING, "boundaries": [0, 60, 80, 90, 101],
                         "default": "outside", "output": {"count": {"$sum": 1}}}},
        ],
        "market_comparisons": [
            {"$group": {"_id": COUNTRY_MARKET, "count": {"$sum": 1}, **capacity_metrics}},
            {"$sort": {"_id": 1}},
        ],
    }
    if scoped:
        facets["prices"] = [
            {"$match": {"price": {"$type": "decimal"}}},
            {"$bucket": {"groupBy": "$price", "boundaries": PRICE_BOUNDS,
                         "default": "outside", "output": {"count": {"$sum": 1}}}},
        ]
        facets["property_prices"] = [
            {"$group": {"_id": "$property_type", "count": {"$sum": 1}, **price_metrics}},
            {"$sort": {"count": -1, "_id": 1}},
        ]
    return [
        {"$match": query},
        {"$project": {
            COUNTRY: 1, MARKET: 1, RATING: 1, "property_type": 1, "room_type": 1,
            "amenities": 1, "accommodates": 1, "price": 1,
        }},
        {"$facet": facets},
    ]


def analyze_market(database, filters=ListingFilters()):
    """Return one dashboard result, with monetary keys only within one market."""
    query = listing_filter(filters)
    with database[LISTINGS].aggregate(market_pipeline(query)) as cursor:
        report = next(cursor)
    empty_summary = {"count": 0, "average_capacity": None, "average_rating": None,
                     "rated_count": 0}
    scope = None
    if has_price_scope(query):
        empty_summary.update(average_price=None, min_price=None, max_price=None)
        scope = {"country": query[COUNTRY], "market": query[MARKET]}
    report["summary"] = next(iter(report["summary"]), empty_summary)
    report["price_scope"] = scope
    return report
