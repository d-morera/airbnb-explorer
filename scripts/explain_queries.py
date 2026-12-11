"""Measure the final MAI-02 query shapes without exposing listing references."""

import sys

from bson import json_util
from pymongo.errors import PyMongoError

from app.config import ConfigurationError, MongoSettings
from app.db import DatabaseUnavailable, FAVORITES, LISTINGS, Mongo
from app.listings import (
    CARD_FIELDS, ListingFilters, detail_pipeline, listing_filter, listing_sort, nearby_pipeline,
)
from scripts.explain_db import experiments, find, summarize_explain


def price_order_plans(database):
    """Measure historical amount sorting globally and for one country."""
    commands = {
        "price_global": find(LISTINGS, {}, projection=CARD_FIELDS,
                             sort=dict(listing_sort("price_asc")), limit=12),
        "price_country": find(LISTINGS, listing_filter(ListingFilters(country="ES")), projection=CARD_FIELDS,
                              sort=dict(listing_sort("price_desc")), limit=12),
    }
    return {key: summarize_explain(database.command(
        "explain", command, verbosity="executionStats",
    )) for key, command in commands.items()}


def report(database):
    """Reuse MAI-01's workload to compare its projections with the real queries."""
    previous = experiments(database)
    old_price = previous["EXP-03"]["filter"]
    market = ListingFilters(country="ES", market="Barcelona",
                            min_capacity=old_price["accommodates"]["$gte"],
                            min_price=old_price["price"]["$gte"], max_price=old_price["price"]["$lte"])
    nominal = listing_filter(market)
    multi = listing_filter(ListingFilters(country="ES", market="Barcelona", min_capacity=2,
                                          amenities=("Wifi", "Kitchen")))
    center = previous["EXP-06"]["pipeline"][0]["$geoNear"]["near"]["coordinates"]
    listing_id = previous["EXP-01"]["filter"]["_id"]
    favorite = database[FAVORITES].find_one({}, {"listing_id": 1})
    favorite_id = favorite["listing_id"] if favorite else listing_id
    commands = {
        "multi_field": find(LISTINGS, multi, projection=CARD_FIELDS, sort={"_id": 1}, limit=25),
        "price_cards": find(LISTINGS, nominal, projection=CARD_FIELDS,
                            sort=dict(listing_sort("price_asc")), limit=25),
        "nearby": {"aggregate": LISTINGS, "cursor": {},
                   "pipeline": nearby_pipeline(*center, 15, ListingFilters(), 25)},
        "detail": {"aggregate": LISTINGS, "cursor": {}, "pipeline": detail_pipeline(listing_id, 1, 10)},
        "favorite": find(FAVORITES, {"listing_id": favorite_id}, limit=1, singleBatch=True),
    }
    return {key: summarize_explain(database.command(
        "explain", command, verbosity="executionStats",
    )) for key, command in commands.items()} | price_order_plans(database)


def main():
    try:
        with Mongo(MongoSettings.from_env()) as mongo:
            evidence = report(mongo.database)
    except (ConfigurationError, DatabaseUnavailable, PyMongoError, ValueError, KeyError) as error:
        print(f"Medición interrumpida ({type(error).__name__}).", file=sys.stderr)
        return 1
    print(json_util.dumps(evidence, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
