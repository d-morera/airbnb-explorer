# System architecture

Airbnb Explorer is a modular Flask application for local use. Routes validate input and render Spanish-language Jinja views. Query services construct MongoDB filters and pipelines. A single lazy PyMongo client pools connections across requests and closes with the app.

| Layer | Implementation |
| --- | --- |
| HTTP | [Application factory](../app/__init__.py) and [routes](../app/web.py), with a database health endpoint, bounded inputs, same-site session cookies and CSRF checks on writes |
| Read services | [Explorer and detail](../app/listings.py) and [market analytics](../app/market.py) |
| Write service | [Saved listings](../app/saved_listings.py), with uniqueness and schema enforced by [database resources](../app/favorites.py) |
| Connection | [Mongo adapter](../app/db.py), using SRV discovery, TLS certificate validation, authentication and bounded timeouts |
| Browser | Jinja-rendered pages, enhanced with responsive filters, image fallbacks, Leaflet maps and Chart.js charts with accessible tables |

Browser requests reach Flask; Flask handles MongoDB access. The browser independently requests image URLs and map tiles. When all candidate photographs for a result card fail, the current result page hides that card by default. The filter can reveal hidden cards on that page. Counts and pagination still describe the server query; the browser does not probe every catalogue image.

## Configuration

| Environment variable | Purpose |
| --- | --- |
| `AIRBNB_MONGO_HOST` | Required Atlas SRV hostname, without scheme, username, password or URI parameters |
| `AIRBNB_MONGO_USERNAME` | Database user, default `airbnb-explorer` |
| `AIRBNB_MONGO_PASSWORD` | Password provided privately to the process |
| `AIRBNB_MONGO_DATABASE` | Database, default `sample_airbnb` |
| `AIRBNB_MONGO_TIMEOUT_MS` | Client timeout, default `8000` |

The optional macOS fallback reads the Keychain service `Airbnb Explorer MongoDB Atlas` for the configured username when no password is supplied. Create the entry privately in Keychain Access. Other platforms use a private environment or secret manager. Flask displays generic connection errors and the command-line tools report sanitized failure categories.

The app binds to loopback for local evaluation. Favorites are shared by all requests using the configured database. The app has no user accounts or tenant isolation.

[Atlas setup and data model](DATABASE.md) · [Query reference](QUERIES.md)
