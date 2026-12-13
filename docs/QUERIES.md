# Query engineering

| Feature | Query behavior | Code |
| --- | --- | --- |
| Multicriteria explorer | Exact country, market and type filters; escaped case-insensitive search across name and description; numeric ranges; optional `$all` for amenities; deterministic sort and pagination | [listings.py](../app/listings.py) |
| Options | Distinct filter values and markets restricted to the selected country | [listings.py](../app/listings.py) |
| Proximity | `$geoNear` uses an indexed GeoJSON point, a radius converted from kilometres to metres and matching catalogue predicates. Distance and ID give repeatable result ordering. | [listings.py](../app/listings.py) |
| Detail | Project the matching string ID, calculate the stored review count and slice the embedded array server-side | [listings.py](../app/listings.py) |
| Market dashboard | A shared filter feeds `$facet`. `$group` computes measures, `$unwind` counts amenities after per-listing deduplication, and `$bucket` builds distributions. Rating means use rated listings as their denominator. | [market.py](../app/market.py) |
| Saved listings | Join each saved reference to its catalogue listing using `$lookup`. Keep notes readable when the lookup finds no match. | [saved_listings.py](../app/saved_listings.py) |

Price values are kept as Decimal128. A range or monetary summary requires both country and market. Global price sorting is available with a warning about unverified source currency.

## Execution plan evidence

The original Atlas study ran `explain` with `executionStats`, without `hint`, three times before and after creating the compound index. The dataset had 5,555 listings. Each row describes the same query before and after the index change.

| Experiment | Query shape | Documents examined | Keys examined | Returned |
| --- | --- | ---: | ---: | ---: |
| EXP-03 | Country + market + price range + capacity, order by price and ID | 5,555 → 28 | 0 → 28 | 25 → 25 |
| EXP-05 | Country + market, order by price and ID, project only ID and price | 5,555 → 0 | 0 → 25 | 25 → 25 |
| EXP-06 | Proximity within 15 km, existing geospatial index | 214 → 214 | 260 → 260 | 25 → 25 |

The leading country and market equality keys allow the planner to scan the ordered price range. Capacity in EXP-03 is a residual predicate and requires a document fetch. The narrower EXP-05 projection is covered by the index; the full card projection is not. The original index occupied 151,552 bytes. The numbers describe work on this sample and specific query plans. They are not end-to-end response times or scalability measurements.

[Before plans](evidence/explain-before.json) · [After plans](evidence/explain-after.json)

## Reproduce the plans

Run the following using your own configured sample and the indexes in [database setup](DATABASE.md#atlas-setup):

```bash
python -m scripts.explain_db
python -m scripts.explain_queries
```

The first command measures the index experiments against the currently configured index inventory. A controlled before/after comparison requires a disposable cluster prepared without the added index, then the same query parameters after adding it. The second command explains the current application shapes, including card projections, detail, nearby search and global or country-only price sorts. Neither script changes the data or index inventory.
