from datetime import datetime, timedelta, timezone

import pytest
from bson import BSON, Decimal128
from bson.codec_options import CodecOptions

from app.listings import ListingFilters, listing_filter, listing_sort, nearby_pipeline
from app.market import market_pipeline


def test_filter_values_are_literals_and_use_native_types():
    date = datetime(2019, 1, 1, tzinfo=timezone.utc)
    query = listing_filter(ListingFilters(
        text="a.*", country="ES", market="Barcelona", min_bathrooms="1.5",
        min_price="29.99", min_rating=0, amenities=("Wifi", "Kitchen", "Wifi"),
        stored_review_since=date,
    ))
    assert query["$or"][0]["name"]["$regex"] == r"a\.\*"
    assert query["price"]["$gte"] == Decimal128("29.99")
    assert query["bathrooms"]["$gte"] == Decimal128("1.5")
    assert query["review_scores.review_scores_rating"] == {"$gte": 0}
    assert query["amenities"] == {"$all": ["Wifi", "Kitchen"]}
    assert query["reviews"] == {"$elemMatch": {"date": {"$gte": date}}}
    assert listing_sort("price_desc") == [("price", -1), ("_id", -1)]


@pytest.mark.parametrize("filters", [
    ListingFilters(country={"$ne": "ES"}),
    ListingFilters(min_price="10"),
    ListingFilters(country="ES", market="Barcelona", min_price="100", max_price="10"),
    ListingFilters(country="ES", market="Barcelona", max_price="Infinity"),
    ListingFilters(min_capacity=True),
])
def test_invalid_filters_are_rejected(filters):
    with pytest.raises(ValueError):
        listing_filter(filters)


def test_price_sorting_keeps_its_tie_break_and_analytics_require_scope():
    assert listing_sort("price_asc") == [("price", 1), ("_id", 1)]
    assert listing_sort("price_desc") == [("price", -1), ("_id", -1)]
    assert listing_sort("rating")[-1] == ("_id", 1)
    assert listing_sort("reviews")[-1] == ("_id", 1)
    unscoped = market_pipeline({})[-1]["$facet"]
    scoped = market_pipeline({"address.country_code": "ES", "address.market": "Barcelona"})[-1]["$facet"]
    assert "prices" not in unscoped and "property_prices" not in unscoped
    assert "prices" in scoped and "property_prices" in scoped


def test_nearby_coordinates_and_distance_units():
    pipeline = nearby_pipeline(2.17, 41.39, 1.5, ListingFilters(country="ES"), 5)
    near = pipeline[0]["$geoNear"]
    assert near["near"] == {"type": "Point", "coordinates": [2.17, 41.39]}
    assert near["maxDistance"] == 1500 and near["query"] == {"address.country_code": "ES"}
    for point in [(181, 41, 1), (2, 91, 1), (2, 41, 0), (2, 41, float("nan"))]:
        with pytest.raises(ValueError):
            nearby_pipeline(*point, ListingFilters(), 5)


@pytest.mark.parametrize(("microseconds", "expected"), [(999000, 999000), (999001, 1000000)])
def test_review_cutoff_survives_bson_encoding(microseconds, expected):
    utc = datetime(2019, 1, 1, tzinfo=timezone.utc)
    local = utc.astimezone(timezone(timedelta(hours=1)))
    query = listing_filter(ListingFilters(stored_review_since=local.replace(microsecond=microseconds)))
    stored = BSON.encode(query).decode(CodecOptions(tz_aware=True))
    assert stored["reviews"]["$elemMatch"]["date"]["$gte"] == utc + timedelta(microseconds=expected)
