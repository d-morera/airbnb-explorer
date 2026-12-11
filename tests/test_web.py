from unittest.mock import MagicMock, patch

import pytest

from app import create_app
from app.db import DatabaseUnavailable


@pytest.fixture
def client():
    app = create_app(mongo=MagicMock())
    app.config.update(TESTING=True)
    return app.test_client()


def test_explorer_renders_options_and_preserves_filters(client):
    options = dict(countries=["ES"], markets=["Barcelona"], property_types=["Apartment"],
                   room_types=["Private room"], amenities=["Wifi", "Kitchen"])
    result = dict(items=[], total=35, page=2, page_size=12)
    with patch("app.listings.filter_options", return_value=options), patch(
        "app.listings.search_listings", return_value=result,
    ) as search:
        response = client.get("/?country=ES&market=Barcelona&amenities=Wifi&amenities=Kitchen&min_price=60&page=2")
    assert response.status_code == 200
    filter_args = search.call_args.args[1]
    assert (filter_args.market, filter_args.amenities, filter_args.min_price) == (
        "Barcelona", ("Wifi", "Kitchen"), "60")
    assert search.call_args.kwargs["page"] == 2
    assert b"amenities=Wifi&amp;amenities=Kitchen&amp;min_price=60&amp;page=3" in response.data


def test_favorite_writes_require_csrf_and_use_local_redirects(client):
    with patch("app.saved_listings.save_favorite") as save:
        assert client.get("/favoritos/123/guardar").status_code == 405
        assert client.post("/favoritos/123/guardar").status_code == 400
        save.assert_not_called()
        with client.session_transaction() as session:
            session["csrf_token"] = "synthetic-token"
        response = client.post("/favoritos/123/guardar", data={
            "csrf_token": "synthetic-token", "return_to": "//example.test/",
        })
        assert response.status_code == 303 and response.location == "/favoritos"
        assert save.call_args.args[1] == "123"


@pytest.mark.parametrize(("total", "previous_page", "last_page"), [(12, 2, 1), (0, 1, 1)])
def test_deleting_a_favorite_returns_to_the_last_valid_page(client, total, previous_page, last_page):
    with client.session_transaction() as session:
        session["csrf_token"] = "synthetic-token"
    deleted = dict(listing=None, listing_id="123", notes="Último favorito de la página")
    remaining = [
        dict(listing=None, listing_id=str(200 + number), notes=f"Favorito restante {number + 1}")
        for number in range(total)
    ]
    pages = [
        dict(items=[deleted], total=total + 1, page=previous_page, page_size=12),
        dict(items=[], total=total, page=previous_page, page_size=12),
        dict(items=remaining, total=total, page=last_page, page_size=12),
    ]
    with patch("app.saved_listings.delete_favorite", return_value=True) as delete, patch(
        "app.saved_listings.list_favorites", side_effect=pages,
    ) as favorites:
        before = client.get(f"/favoritos?page={previous_page}")
        assert "Último favorito de la página" in before.get_data(as_text=True)
        response = client.post("/favoritos/123/eliminar", data={
            "csrf_token": "synthetic-token",
            "return_to": f"/favoritos?page={previous_page}",
        }, follow_redirects=True)

    assert response.status_code == 200
    expected_redirects = [303, 302] if previous_page != last_page else [303]
    assert [redirect.status_code for redirect in response.history] == expected_redirects
    assert response.request.args["page"] == str(last_page)
    html = response.get_data(as_text=True)
    assert "Favorito eliminado." in html
    assert "Último favorito de la página" not in html
    for favorite in remaining:
        assert favorite["notes"] in html
    if not remaining:
        assert "Todavía no tienes favoritos" in html
    expected_pages = [previous_page, previous_page]
    if previous_page != last_page:
        expected_pages.append(last_page)
    assert [call.kwargs["page"] for call in favorites.call_args_list] == expected_pages
    assert delete.call_args.args[1] == "123"


def test_detail_handles_missing_listing_and_sanitizes_database_failure(client):
    with patch("app.listings.get_listing", return_value=None):
        assert client.get("/alojamientos/missing").status_code == 404
    with patch("app.listings.get_listing", side_effect=DatabaseUnavailable("SYNTHETIC_SECRET")):
        response = client.get("/alojamientos/missing")
    assert response.status_code == 503
    assert b"SYNTHETIC_SECRET" not in response.data


def test_detail_treats_review_content_as_text(client):
    listing = dict(_id="123", name="Ejemplo de prueba", photo_urls=[], reviews=[{
        "comments": "<script>alert(1)</script>",
    }], stored_review_count=1, is_favorite=False)
    with patch("app.listings.get_listing", return_value=listing):
        response = client.get("/alojamientos/123")
    assert response.status_code == 200
    assert b"&lt;script&gt;alert(1)&lt;/script&gt;" in response.data


def test_detail_preserves_rating_scales_and_only_meters_in_range_scores(client):
    listing = dict(
        _id="123", name="Ejemplo de prueba", photo_urls=[], reviews=[], stored_review_count=0,
        is_favorite=False, review_scores={
            "review_scores_rating": 94, "review_scores_cleanliness": 8, "review_scores_accuracy": 11,
        },
    )
    with patch("app.listings.get_listing", return_value=listing):
        response = client.get("/alojamientos/123")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert '94<small>/100</small>' in html
    assert '8<small>/10</small>' in html
    assert '11<small>/10</small>' in html
    assert html.count('<meter ') == 1
    assert 'max="10" value="8"' in html


def test_market_renders_zero_lower_bound(client):
    report = dict(summary=dict(count=1, average_capacity=2, average_rating=40, rated_count=1),
                  price_scope=None, ratings=[{"_id": 0, "count": 1}])
    with patch("app.listings.filter_options", return_value={"countries": [], "markets": []}), patch(
        "app.market.analyze_market", return_value=report,
    ):
        response = client.get("/mercado")
    assert response.status_code == 200
    assert "0–59" in response.get_data(as_text=True)


def test_market_table_keeps_exact_decimal_while_chart_uses_number(client):
    from bson import Decimal128
    from app.web import chart_data

    precise = "67.12345678901234567890123456789012"
    report = dict(summary=dict(count=1, average_capacity=2, average_rating=40, rated_count=1),
                  price_scope=None, property_prices=[{"_id": "Apartment", "average_price": Decimal128(precise)}])
    chart = chart_data(report)[0]
    assert chart["table"][0]["value"] == Decimal128(precise)
    assert chart["plot"]["values"] == [float(precise)]
    with patch("app.listings.filter_options", return_value={"countries": [], "markets": []}), patch(
        "app.market.analyze_market", return_value=report,
    ):
        response = client.get("/mercado")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert '<summary>67,12&nbsp;€ <span class="exact-label">Valor exacto</span></summary>' in html
    assert f"<code>{precise}</code>" in html


def test_options_keep_exact_values_in_markup_and_filter_call(client):
    from urllib.parse import urlencode

    value = " Demo  market "
    filters = {key: value for key in ("market", "property_type", "room_type", "amenities")}
    options = dict(countries=["ES"], markets=[value], property_types=[value],
                   room_types=[value], amenities=[value])
    result = dict(items=[], total=0, page=1, page_size=12)
    with patch("app.listings.filter_options", return_value=options), patch(
        "app.listings.search_listings", return_value=result,
    ) as search:
        response = client.get("/?" + urlencode(filters))
        assert client.get("/opciones/mercados?country=ES").json == [value]
    assert response.status_code == 200
    assert response.get_data(as_text=True).count(f'<option value="{value}" selected>') == 4
    parsed = search.call_args.args[1]
    assert (parsed.market, parsed.property_type, parsed.room_type, parsed.amenities) == (
        value, value, value, (value,))

@pytest.mark.parametrize(("scope", "warns"), [
    ("", True), ("&country=ES", True), ("&country=ES&market=Barcelona", False),
])
@pytest.mark.parametrize("sort", ["price_asc", "price_desc"])
def test_price_sort_warns_only_without_a_single_market(client, scope, warns, sort):
    options = dict(countries=["ES"], markets=["Barcelona"], property_types=[], room_types=[], amenities=["Wifi"])
    result = dict(items=[], total=25, page=2, page_size=12)
    with patch("app.listings.filter_options", return_value=options), patch(
        "app.listings.search_listings", return_value=result,
    ) as search:
        response = client.get(f"/?sort={sort}&amenities=Wifi&page=2{scope}")

    assert response.status_code == 200
    assert search.call_args.args[1].amenities == ("Wifi",)
    assert (search.call_args.kwargs["sort"], search.call_args.kwargs["page"]) == (sort, 2)
    assert (b'class="sort-warning"' in response.data) is warns


@pytest.mark.parametrize(("query", "message"), [
    ("min_price=10", "Para filtrar por precio"),
    ("market=Barcelona&min_price=80&max_price=20", "El precio mínimo debe ser menor o igual"),
    ("market=Barcelona&min_price=NaN", "Introduce importes de precio válidos"),
    ("mode=nearby&longitude=200&latitude=41&radius=3", "Introduce una longitud entre"),
    ("mode=nearby&longitude=2&latitude=41&radius=-1", "Introduce un radio válido"),
    ("min_rating=101", "El mínimo de puntuación debe ser un entero"),
])
def test_explorer_errors_are_specific_and_keep_valid_selections(client, query, message):
    options = dict(countries=["ES"], markets=["Barcelona"], property_types=[], room_types=[], amenities=["Wifi"])
    with patch("app.listings.filter_options", return_value=options):
        response = client.get(f"/?country=ES&amenities=Wifi&{query}")

    assert response.status_code == 400
    html = response.get_data(as_text=True)
    assert message in html
    assert '<option value="ES" selected>' in html
    assert '<option value="Wifi" selected>' in html
