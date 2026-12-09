from datetime import timezone

import pytest

from app.favorites import NOTES_LIMIT, favorite_document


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
