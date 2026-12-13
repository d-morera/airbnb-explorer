# Airbnb Explorer

**MongoDB query engineering, from execution plans to a working Flask application.**

Airbnb Explorer uses real historical listing data from MongoDB Atlas's `sample_airbnb` dataset. The application was verified against all 5,555 listings in Atlas and loads original listing photos when their source URLs still work. It combines indexed multicriteria search, GeoJSON proximity queries, market aggregations and a separate, validated collection for saved listings.

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB)](#technology-stack)
[![MongoDB Atlas](https://img.shields.io/badge/MongoDB-Atlas-00684A)](#data-integration)
[![Unit tests](https://github.com/d-morera/airbnb-explorer/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/d-morera/airbnb-explorer/actions/workflows/tests.yml?query=branch%3Amain)

| **5,555** historical listings | **2** application collections | **5,555 → 28** documents examined |
| :---: | :---: | :---: |
| [Full-collection audit](docs/evidence/atlas-audit-b.json) | [Document model](docs/DATABASE.md) | [One indexed query on Atlas](docs/QUERIES.md#execution-plan-evidence) |

![Airbnb Explorer demo showing a filtered search, listing detail, nearby results, market charts and a saved listing](docs/assets/demo.gif)

*Repository demo of the real application. This recording uses example listings, reviews and illustrations in a separate MongoDB database so that the GIF can be shared without redistributing the original listing photos or reviews. The application and Atlas measurements use the real historical dataset.*

[Architecture](#system-architecture) · [Query engineering](#database--query-engineering) · [Screenshots](#application-showcase) · [Run locally](#getting-started)

## Engineering highlights

| Design decision | How it works |
| --- | --- |
| Keep the source catalogue read-only | Embed amenities, location, review scores and stored reviews in each listing. Write saved listings and notes to a separate collection keyed by the original string ID. |
| Match the index to the query shape | Country and market restrict the index scan. Price and listing ID define a stable sort. Remaining predicates, such as capacity, are checked against the selected documents. |
| Search by distance at the database | Store coordinates as GeoJSON `[longitude, latitude]` and run `$geoNear` on a `2dsphere` index with a bounded radius. |
| Produce dashboard summaries in MongoDB | Use `$facet` to compute distributions and comparisons over a common selection. Keep the denominator for each average rating visible. |

## System architecture

```mermaid
flowchart LR
    Browser["Browser<br/>Explorer · Detail · Market · Saved listings"]
    Flask["Flask routes<br/>Validation · Sessions · Jinja"]
    Reads["Query services<br/>Search · Detail · Market"]
    Saved["Saved-listing service"]
    Driver["PyMongo<br/>Pooled client · TLS"]
    subgraph Database["MongoDB Atlas · sample_airbnb"]
        Listings[("listingsAndReviews<br/>Source catalogue")]
        Favorites[("favorites<br/>Validated writes")]
    end
    Browser <-->|"HTTP on localhost"| Flask
    Flask --> Reads
    Flask --> Saved
    Reads --> Driver
    Saved --> Driver
    Driver -->|read| Listings
    Driver -->|read and write| Favorites
```

[Architecture and operating boundaries](docs/ARCHITECTURE.md)

## Data integration

The original cluster used Atlas's built-in sample loader to import MongoDB's `sample_airbnb` dataset. The application consumes those existing BSON documents. [MongoDB Atlas sample data](https://www.mongodb.com/docs/manual/sample-data/) · [Dataset reference](https://www.mongodb.com/docs/manual/sample-data/sample-airbnb/)

- **Import:** Atlas loads the catalogue into `sample_airbnb.listingsAndReviews`. The app uses string IDs, BSON Decimal128 prices, GeoJSON points and embedded review documents as stored.
- **Integration:** `scripts.audit_db` profiles the collection in place. `scripts.init_db` creates or verifies the app-owned `favorites` collection, including its validator and unique index. Query projections and aggregations shape the data at read time.
- **Transfer and migration:** A transfer copies data between environments. A migration changes the database or schema and validates the transition. The project implements neither workflow.

[Data model, indexes and role setup](docs/DATABASE.md)

## Database & query engineering

The multicriteria explorer builds a PyMongo filter from the validated inputs. The following shape shows a subset of the Atlas plan experiment for a scoped price range:

```python
query = {
    "address.country_code": "ES",
    "address.market": "Barcelona",
    "accommodates": {"$gte": 2},
    "price": {"$gte": Decimal128("50"), "$lte": Decimal128("120")},
}
cursor = db.listingsAndReviews.find(query).sort([("price", 1), ("_id", 1)])
```

| Query pattern | MongoDB operation |
| --- | --- |
| Location and radius | `$geoNear` with `address.location_2dsphere`, distances in metres and a deterministic tie-break. |
| Market overview | `$facet`, `$group` and `$bucket` produce counts, averages and distributions. |
| Listing detail | `_id` lookup with a projected slice of the embedded review array. |
| Saved listings | `$lookup` matches `favorites.listing_id` to the catalogue ID. A unique index prevents duplicate saves. |

### Measured on Atlas

| `executionStats` metric | Before | After |
| --- | ---: | ---: |
| Documents examined | 5,555 | 28 |
| Index keys examined | 0 | 28 |
| Results returned | 25 | 25 |

The planner switched from a collection scan with a blocking sort to the compound country, market, price and listing ID index. These are server-side counts for one query shape on the 5,555-document sample. [Method, plans and reproduction](docs/QUERIES.md#execution-plan-evidence)

## Application showcase

| Listing detail and embedded reviews | Market dashboard and distributions |
| --- | --- |
| ![Listing detail with property attributes and saved-listing controls](docs/assets/listing-detail.jpg) | ![Market dashboard with summary indicators and rendered charts](docs/assets/market-dashboard.jpg) |

[Full explorer screenshot](docs/assets/explorer.jpg) · [Saved-listing notes](docs/assets/saved-listings.jpg) · All screenshots use the same synthetic demo dataset.

## Technology stack

| Responsibility | Tools |
| --- | --- |
| Frontend | Jinja, Bootstrap, CSS, vanilla JavaScript, Leaflet, Chart.js |
| Backend | Python 3.12, Flask, PyMongo |
| Database and cloud | MongoDB Atlas, BSON, GeoJSON, compound and geospatial indexes |
| Testing and CI | pytest, GitHub Actions |

## Quality & testing

Run `python -m pytest -m "not atlas"` from the virtual environment. GitHub Actions runs the same suite on Ubuntu with Python 3.12 and checks dependency consistency. The release-preparation run passed **116 tests** locally and selected out **12 Atlas integrations**. Tests exercise query shaping, validation, error handling, Flask routes and the Atlas test safety controls.

The separately marked live suite requires a dedicated test cluster, explicit opt-in and exact role verification. Its writes are limited to owned test favorites and it verifies cleanup. [How to run the live suite](docs/DATABASE.md#optional-atlas-integration-tests)

## Getting started

**Required:** Python 3.12, Git and your own MongoDB Atlas project and cluster. Enable network access for your client IP, load the official `sample_airbnb` dataset and create a scoped database user. [Complete database setup](docs/DATABASE.md#atlas-setup)

```bash
git clone https://github.com/d-morera/airbnb-explorer.git
cd airbnb-explorer
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
```

On Windows PowerShell, create the environment with `py -3.12 -m venv .venv` and activate it with `.\.venv\Scripts\Activate.ps1`. If activation is unavailable, use `.\.venv\Scripts\python.exe` in the commands below.

Set `AIRBNB_MONGO_HOST` to your cluster's SRV hostname without the URI scheme and set `AIRBNB_MONGO_USERNAME` to your scoped database user. Provide `AIRBNB_MONGO_PASSWORD` through a private environment or use the optional macOS Keychain entry. The app reads the process environment. [.env.example](.env.example) · [Configuration reference](docs/ARCHITECTURE.md#configuration)

```bash
python -m scripts.init_db
python -m flask --app app:create_app run --host 127.0.0.1 --port 5093
```

Open [the local app](http://127.0.0.1:5093/) or check [database connectivity](http://127.0.0.1:5093/health).

## Project structure

```text
app/        Flask routes, database access, queries, templates and static assets
scripts/    Resource setup, aggregate data audits and execution-plan measurements
tests/      Unit and opt-in Atlas integration tests
docs/       Architecture, database and query guides, evidence and demo assets
.github/    Python 3.12 CI workflow
```

## Data sources, limitations & license

The Atlas sample is a historical snapshot derived from Inside Airbnb. Current Inside Airbnb downloads are published with their own data policies and attribution requirements. Check the rights applicable to the exact snapshot and third-party material, including listing images, before redistributing them. The repository includes aggregate evidence from the real Atlas data and separate screenshots made with a demo dataset. [Inside Airbnb data policies](https://insideairbnb.com/data-policies/) · [Atlas dataset reference](https://www.mongodb.com/docs/manual/sample-data/sample-airbnb/)

Historical prices use a euro symbol in the interface for display. The source currency is unverified and the application performs no currency conversion. Price filters require a single country and market. The displayed review count and size of the stored review array may differ.

Airbnb Explorer is an independent project with no affiliation with Airbnb. No repository-wide software license has been granted. Vendored frontend libraries carry their respective [license notices](app/static/vendor/).
