"""Run read-only executionStats experiments against the current dataset."""

import sys
from datetime import datetime, timezone
from decimal import Decimal

from bson import Decimal128, json_util
from pymongo.errors import PyMongoError

from app.config import ConfigurationError, MongoSettings
from app.db import DatabaseUnavailable, FAVORITES, LISTINGS, Mongo


REPETITIONS = 3
LIMIT = 25
MARKET = {"address.country_code": "ES", "address.market": "Barcelona"}
AMENITIES = ["Wifi", "Kitchen"]


def find(collection, filter_, **options):
    return {"find": collection, "filter": filter_, **options}


def experiments(database, favorite_listing_id=None):
    """Choose real parameters, including an opaque ID and an approximate center."""
    anchor = database[LISTINGS].find_one(
        {**MARKET, "price": {"$type": "decimal"}, "beds": {"$type": "int"},
         "amenities": {"$all": AMENITIES}},
        {field: 1 for field in ("property_type", "room_type", "beds", "accommodates",
                                "price", "address.location.coordinates")},
        sort=[("_id", 1)],
    )
    if anchor is None:
        raise ValueError("No hay un alojamiento representativo para los experimentos.")
    nominal = anchor["price"].to_decimal()
    limits = {"$gte": Decimal128(nominal * Decimal("0.75")),
              "$lte": Decimal128(nominal * Decimal("1.25"))}
    center = [round(coord, 2) for coord in anchor["address"]["location"]["coordinates"]]
    sort_price = {"price": 1, "_id": 1}
    projection = {"_id": 1, "price": 1}
    return {
        "EXP-01": find(LISTINGS, {"_id": anchor["_id"]}, projection={"_id": 1}, limit=1),
        "EXP-02": find(LISTINGS, {key: anchor[key] for key in ("property_type", "room_type", "beds")},
                       projection={"_id": 1}, limit=LIMIT),
        "EXP-03": find(LISTINGS, {**MARKET, "accommodates": {"$gte": min(4, anchor["accommodates"])},
                                "price": limits}, projection=projection, sort=sort_price, limit=LIMIT),
        "EXP-04": find(LISTINGS, {"amenities": {"$all": AMENITIES}},
                       projection={"_id": 1}, limit=LIMIT),
        "EXP-05": find(LISTINGS, MARKET, projection=projection, sort=sort_price, limit=LIMIT),
        "EXP-06": {"aggregate": LISTINGS, "cursor": {}, "pipeline": [
            {"$geoNear": {"near": {"type": "Point", "coordinates": center},
                          "key": "address.location", "distanceField": "distance_m",
                          "maxDistance": 15000, "spherical": True}},
            {"$limit": LIMIT}, {"$project": {"_id": 1, "distance_m": 1}},
        ]},
        "EXP-07": {"aggregate": LISTINGS, "cursor": {}, "pipeline": [
            {"$match": {"address.country_code": "ES"}},
            {"$group": {"_id": "$address.market", "listings": {"$sum": 1},
                        "mean_accommodates": {"$avg": "$accommodates"}}},
            {"$sort": {"_id": 1}},
        ]},
        "EXP-08": find(FAVORITES, {"listing_id": favorite_listing_id or anchor["_id"]},
                       projection={"_id": 1}, limit=1),
    }


def plan_nodes(plan):
    """Extract plan topology and index names without index bounds or literals."""
    if isinstance(plan, dict):
        if "stage" in plan:
            yield {key: plan[key] for key in ("stage", "indexName") if key in plan}
        for key, value in plan.items():
            if key not in {"slotBasedPlan", "indexBounds", "filter"}:
                yield from plan_nodes(value)
    elif isinstance(plan, list):
        for value in plan:
            yield from plan_nodes(value)


def summarize_explain(explanation):
    stages = explanation.get("stages", [])
    cursor = next((stage[key] for stage in stages for key in ("$cursor", "$geoNearCursor")
                   if key in stage), explanation)
    planner = cursor["queryPlanner"]
    stats = cursor["executionStats"]
    n_returned = next((stage["nReturned"] for stage in reversed(stages) if "nReturned" in stage),
                      stats["nReturned"])
    documents = stats["totalDocsExamined"]
    pipeline = [next(key for key in stage if key.startswith("$")) for stage in stages]
    return {
        "winning_plan": list(plan_nodes(planner["winningPlan"])),
        "pipeline_stages": pipeline,
        "documents_examined": documents,
        "keys_examined": stats["totalKeysExamined"],
        "n_returned": n_returned,
        "docs_per_result": round(documents / n_returned, 3) if n_returned else None,
        "server_execution_time_ms": stats["executionTimeMillis"],
        "pipeline_time_estimate_ms": next(
            (stage["executionTimeMillisEstimate"] for stage in reversed(stages)
             if "executionTimeMillisEstimate" in stage), None,
        ),
    }


def measure(database, experiment_id, command):
    public_command = command.copy()
    if experiment_id in {"EXP-01", "EXP-08"}:
        field = "_id" if experiment_id == "EXP-01" else "listing_id"
        public_command["filter"] = {field: "<referencia real omitida>"}
    samples = [summarize_explain(database.command(
        "explain", command, verbosity="executionStats", maxTimeMS=15000,
    )) for _ in range(REPETITIONS)]
    return {"operation": public_command, "repetitions": samples}


def report(database, favorite_listing_id=None):
    """Explain eight operations and keep only aggregate evidence."""
    collection = database[LISTINGS]
    return {
        "observed_at_utc": datetime.now(timezone.utc),
        "verbosity": "executionStats",
        "hint_used": False,
        "favorite_controlled_document": favorite_listing_id is not None,
        "listings_indexes": collection.index_information(),
        "favorites_indexes": database[FAVORITES].index_information(),
        "listings_index_sizes_bytes": database.command("collStats", LISTINGS)["indexSizes"],
        "experiments": {
            name: measure(database, name, command)
            for name, command in experiments(database, favorite_listing_id).items()
        },
    }


def main():
    try:
        with Mongo(MongoSettings.from_env()) as mongo:
            mongo.ping()
            result = report(mongo.database)
    except (ConfigurationError, DatabaseUnavailable, ValueError):
        print("Configuración o parámetros de los experimentos no disponibles.", file=sys.stderr)
        return 1
    except (PyMongoError, KeyError) as error:
        print(f"Experimentos interrumpidos ({type(error).__name__}, código {getattr(error, 'code', None)}).",
              file=sys.stderr)
        return 1
    print(json_util.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
