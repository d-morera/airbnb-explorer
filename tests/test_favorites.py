from datetime import timezone
from copy import deepcopy
from unittest.mock import MagicMock

import pytest
from pymongo.errors import ConnectionFailure, OperationFailure

from app.db import DatabaseUnavailable, FAVORITES, LISTINGS
from app.favorites import (
    InitializationError, ListingNotFound, NOTES_LIMIT, VALIDATOR, UNIQUE_INDEX,
    ensure_resources, favorite_document, require_listing,
)


def test_favorite_document_sets_utc_and_trims_notes():
    document = favorite_document("12345", "  Nota sintética  ")
    assert document["listing_id"] == "12345"
    assert document["notes"] == "Nota sintética"
    assert document["created_at"] == document["updated_at"]
    assert document["created_at"].tzinfo == timezone.utc
    assert favorite_document("12345")["notes"] == ""


@pytest.mark.parametrize(("listing_id", "notes"), [
    ("", ""), (" 1", ""), ("12\n3", ""), (12, ""), ("123", None),
    ("123", "x" * (NOTES_LIMIT + 1)),
])
def test_favorite_document_rejects_incompatible_values(listing_id, notes):
    with pytest.raises(ValueError):
        favorite_document(listing_id, notes)


@pytest.mark.parametrize("invalid", [
    "123\n", "123\r", "123\r\n", "123 ", "\u00a0123", "123\t", "12\x1c3", "", 123,
])
def test_listing_id_rejects_whitespace_without_normalizing(invalid):
    with pytest.raises(ValueError):
        favorite_document(invalid)


def test_listing_id_accepts_opaque_strings():
    assert favorite_document("Ab-123")["listing_id"] == "Ab-123"


def test_reference_checks_only_the_exact_listing_id():
    database = MagicMock()
    listings = database["listingsAndReviews"]
    listings.find_one.return_value = {"_id": "00123"}
    require_listing(database, "00123")
    listings.find_one.assert_called_once_with({"_id": "00123"}, {"_id": 1})


def test_invalid_reference_does_not_query_mongodb():
    database = MagicMock()
    with pytest.raises(ValueError):
        require_listing(database, "123\n")
    database.__getitem__.assert_not_called()


def test_reference_distinguishes_absence_and_network_failure():
    database = MagicMock()
    listings = database["listingsAndReviews"]
    listings.find_one.return_value = None
    with pytest.raises(ListingNotFound):
        require_listing(database, "00123")
    listings.find_one.side_effect = ConnectionFailure("información privada")
    with pytest.raises(DatabaseUnavailable) as error:
        require_listing(database, "00123")
    assert "información privada" not in str(error.value)


@pytest.fixture
def mongodb_metadata():
    database = MagicMock()
    collections = {name: MagicMock() for name in (LISTINGS, FAVORITES)}
    database.__getitem__.side_effect = collections.__getitem__
    collections[LISTINGS].find_one.return_value = {"_id": "123"}
    collections[FAVORITES].index_information.return_value = {
        UNIQUE_INDEX: {"key": [("listing_id", 1)], "unique": True},
    }
    metadata = {"type": "collection", "options": {"validator": deepcopy(VALIDATOR)}}
    database.list_collections.side_effect = lambda **kwargs: iter([metadata])
    return database, collections, metadata


def test_existing_valid_resources_are_read_only(mongodb_metadata):
    database, collections, _ = mongodb_metadata
    ensure_resources(database)
    database.create_collection.assert_not_called()
    collections[FAVORITES].create_index.assert_not_called()


def test_refuses_incompatible_existing_validator(mongodb_metadata):
    database, collections, metadata = mongodb_metadata
    metadata["options"]["validationAction"] = "warn"
    with pytest.raises(InitializationError):
        ensure_resources(database)
    database.create_collection.assert_not_called()
    database.command.assert_not_called()
    collections[FAVORITES].create_index.assert_not_called()


def test_refuses_incompatible_existing_index(mongodb_metadata):
    database, collections, _ = mongodb_metadata
    collection = collections[FAVORITES]
    collection.index_information.return_value[UNIQUE_INDEX]["unique"] = False
    with pytest.raises(InitializationError):
        ensure_resources(database)
    collection.create_index.assert_not_called()
    collection.drop_index.assert_not_called()


def test_permission_failure_before_metadata_change(mongodb_metadata):
    database, collections, _ = mongodb_metadata
    database.list_collections.side_effect = OperationFailure("forbidden", 13)
    with pytest.raises(OperationFailure) as error:
        ensure_resources(database)
    assert error.value.code == 13
    database.create_collection.assert_not_called()
    collections[FAVORITES].create_index.assert_not_called()


def test_initialization_stops_when_server_unavailable(mongodb_metadata):
    database, collections, _ = mongodb_metadata
    collections[LISTINGS].find_one.side_effect = ConnectionFailure("network")
    with pytest.raises(ConnectionFailure):
        ensure_resources(database)
    database.list_collections.assert_not_called()
    database.create_collection.assert_not_called()
