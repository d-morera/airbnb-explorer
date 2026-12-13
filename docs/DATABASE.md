# MongoDB data model and setup

## Atlas setup

1. Create a cluster in your own Atlas project. Allow the client IP that will run the app. Add the narrowest applicable entry, preferably a temporary single-IP rule. [Atlas IP access list](https://www.mongodb.com/docs/atlas/security/ip-access-list/)
2. Use Atlas's sample loader to load `sample_airbnb`. Verify that `sample_airbnb.listingsAndReviews` exists and has string IDs. Where Atlas offers selection, choose that dataset. [Atlas sample data](https://www.mongodb.com/docs/manual/sample-data/)
3. Use a scoped database user. Give the app `find` on `listingsAndReviews` and give its operational commands the specific metadata, index and favorite actions they require. Create roles in Atlas and assign them to database users. [Atlas custom database roles](https://www.mongodb.com/docs/atlas/security-add-mongodb-roles/)
4. Set the application's [environment variables](ARCHITECTURE.md#configuration) and run `python -m scripts.init_db`. The initializer creates or verifies `favorites`, its strict/error validator and its non-sparse, non-partial unique index. It stops on incompatible metadata.
5. Check the listing index inventory. The sample normally includes a `2dsphere` index on `address.location`. If it is absent, use an authorized setup account to create it with the key shown below. Use the same setup account to create the compound index for the scoped price query. Leave document writes disabled on the catalogue.

In `mongosh`, select your Atlas sample database and run the applicable setup commands:

```javascript
use sample_airbnb
db.listingsAndReviews.createIndex({ "address.location": "2dsphere" })
db.listingsAndReviews.createIndex(
  { "address.country_code": 1, "address.market": 1, price: 1, _id: 1 },
  { name: "country_market_price_listing_id" }
)
```

Check existing definitions first. The original implementation reused the sample's geospatial index.

## Model and integrity

| Collection | Shape | Access |
| --- | --- | --- |
| `listingsAndReviews` | BSON string `_id`; embedded `address`, `host`, `availability` and `review_scores`; arrays for `amenities` and `reviews`; BSON Decimal128 `price` | Catalogue reads |
| `favorites` | ObjectId `_id`, original string `listing_id`, `notes`, BSON dates `created_at` and `updated_at` | App-owned writes |

The application verifies the referenced listing before saving. MongoDB enforces the favorite shape and unique listing reference; the join and the reference check are implemented by the application. A favorite remains accessible when its source listing disappears.

| Index | Purpose |
| --- | --- |
| Listings `_id_` | Primary ID and detail lookup |
| Listings `name_1`, `property_type_1_room_type_1_beds_1` | Existing sample indexes |
| Listings `address.location_2dsphere` | GeoJSON proximity queries |
| Listings `country_market_price_listing_id` | Country/market equality, price and stable ID sort |
| Favorites `_id_`, `listing_id_unique` | Record identity and unique listing reference |

The full-collection audit counted 5,555 listings and identified two application collections. The review array length differed from the declared count in 244 cases. Use the stored count for pagination. Source price units remain unverified. An HTTPS image URL in stored data does not establish that the image can be fetched.

Run `python -m scripts.audit_db` for aggregate coverage and index statistics. [Recorded audit](evidence/atlas-audit-b.json) · [Query evidence](QUERIES.md)

## Optional Atlas integration tests

Use a **dedicated test cluster** with the same sample and index setup. Create the `airbnbExplorer` custom role with exactly the following privilege set, then assign it to the database user `airbnb-explorer`. The fixture verifies the authenticated identity, role and effective privileges before using test resources.

| Resource in `sample_airbnb` | Actions expected by the fixture |
| --- | --- |
| Database | `dbStats`, `listCollections` |
| `listingsAndReviews` | `collStats`, `createIndex`, `find`, `listIndexes` |
| `favorites` | `collStats`, `createCollection`, `createIndex`, `find`, `insert`, `listIndexes`, `remove`, `update` |

Set the application connection variables for that test cluster. Independently set `AIRBNB_TEST_ATLAS_HOST` to the approved test hostname and `AIRBNB_TEST_ATLAS=1`, then run `python -m pytest -m atlas`. The test hostname must exactly match `AIRBNB_MONGO_HOST`. Tests use bounded candidate selection and track their own writes by ID and ownership marker. Review the suite's cleanup result before reusing the database.

## Implementation limits

Uncommon SASLprep failures may be reported through generic connection error handling. Resource verification checks the expected favorite validator, collation and index properties. It does not audit every retention or collection policy, including all TTL configurations and capped collections.
