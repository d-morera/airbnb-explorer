"""HTTP routes and presentation adapters for the local Flask application."""

from datetime import datetime, timezone
from decimal import Decimal
from hmac import compare_digest
from math import ceil
from secrets import token_urlsafe
from urllib.parse import urlencode, urlsplit

from bson import Decimal128
from flask import (
    Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, session, url_for,
)
from pymongo.errors import PyMongoError

from app import listings, market, saved_listings
from app.bson_types import decimal_text
from app.db import DatabaseUnavailable
from app.favorites import ListingNotFound
from app.presentation import exact_amount, number_es


ui = Blueprint("ui", __name__)
SORTS = {
    "id": "Identificador", "price_asc": "Precio de menor a mayor",
    "price_desc": "Precio de mayor a menor", "rating": "Mejor puntuación",
    "reviews": "Más reseñas declaradas",
}
COUNTRY_NAMES = {
    "AU": "Australia", "BR": "Brasil", "CA": "Canadá", "CN": "China",
    "ES": "España", "HK": "Hong Kong", "PT": "Portugal", "TR": "Turquía", "US": "Estados Unidos",
}
PAGE_SIZE = 12
PRICE_ORDER_NOTICE = "Ordenación por importe histórico. Los valores pueden corresponder a distintas unidades monetarias."
LISTING_ERROR_MESSAGES = {
    "price_scope": "Para filtrar por precio, selecciona un país y un mercado.",
    "price_format": "Introduce importes de precio válidos, iguales o mayores que cero.",
    "price_range": "El precio mínimo debe ser menor o igual que el máximo.",
    "coordinates": "Introduce una longitud entre −180 y 180 y una latitud entre −90 y 90.",
    "radius": "Introduce un radio válido mayor que cero, en kilómetros.",
    "sort": "Selecciona un criterio de ordenación disponible.",
}


def database():
    return current_app.extensions["mongo"].database


def filters_from_query():
    values = {key: request.args.get(key) or None for key in (
        "text", "country", "market", "property_type", "room_type", "min_bathrooms",
        "min_price", "max_price",
    )}
    for key, label, ceiling in (
        ("min_capacity", "personas", 2**31 - 1), ("min_bedrooms", "dormitorios", 2**31 - 1),
        ("min_beds", "camas", 2**31 - 1), ("min_rating", "puntuación", 100),
    ):
        raw = request.args.get(key)
        if raw:
            try:
                values[key] = listings.bounded_int(int(raw), 0, ceiling)
            except ValueError:
                raise ExplorerInputError(f"El mínimo de {label} debe ser un entero entre 0 y {number_es(ceiling, 0)}.") from None
    if since := request.args.get("stored_review_since"):
        try:
            values["stored_review_since"] = datetime.strptime(since, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            raise ExplorerInputError("Introduce una fecha de reseña válida.") from None
    values["amenities"] = tuple(request.args.getlist("amenities"))
    return listings.ListingFilters(**values)


def requested_page():
    return listings.bounded_int(int(request.args.get("page", 1)), 1, 2**31 - 1)


def _url_with_args(args):
    base = url_for(request.endpoint, **request.view_args)
    return base + "?" + urlencode(list(args.items(multi=True))) if args else base


def page_url(page):
    args = request.args.copy()
    args["page"] = str(page)
    return _url_with_args(args)


def active_filters():
    tags = []
    fields = {
        "text": "Búsqueda", "country": "País", "market": "Mercado",
        "property_type": "Propiedad", "room_type": "Habitación", "min_capacity": "Personas",
        "min_bedrooms": "Dormitorios", "min_beds": "Camas", "min_bathrooms": "Baños",
        "min_rating": "Puntuación mín.", "min_price": "Precio mín.", "max_price": "Precio máx.",
        "stored_review_since": "Reseñas desde", "amenities": "Servicio",
    }
    for key, label in fields.items():
        values = request.args.getlist(key) if key == "amenities" else [request.args.get(key)]
        for value in dict.fromkeys(values):
            if not value:
                continue
            args = request.args.copy()
            args.pop("page", None)
            args.poplist(key)
            if key == "amenities":
                args.setlist(key, [item for item in values if item != value])
            if key == "country":
                args.pop("market", None)
            if key in {"country", "market"}:
                args.pop("min_price", None)
                args.pop("max_price", None)
            display = COUNTRY_NAMES.get(value, value) if key == "country" else value
            tags.append((f"{label}: {display}", _url_with_args(args)))
    return tags


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = token_urlsafe(32)
    return session["csrf_token"]


def require_csrf():
    expected = session.get("csrf_token")
    token = request.form.get("csrf_token", "")
    if not expected or not token.isascii() or not compare_digest(expected, token):
        abort(400, description="La sesión del formulario ha caducado. Recarga la página y vuelve a intentarlo.")


def local_return():
    target = request.form.get("return_to", "")
    if not target.startswith("/") or target.startswith("//") or "\\" in target:
        return url_for("ui.favorites")
    if any(ord(char) < 32 or ord(char) == 127 for char in target):
        return url_for("ui.favorites")
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc:
        return url_for("ui.favorites")
    allowed = {url_for("ui.explore"), url_for("ui.favorites")}
    if parsed.path in allowed or parsed.path.startswith("/alojamientos/"):
        return target
    return url_for("ui.favorites")


def card_photos(row):
    images = row.get("images") or {}
    candidates = (images.get(field) for field in listings.PHOTO_FIELDS)
    return list(dict.fromkeys(url for url in candidates if listings._https_url(url)))


@ui.app_context_processor
def template_helpers():
    return {
        "csrf_token": csrf_token, "page_url": page_url, "number_es": number_es, "exact_amount": exact_amount,
        "card_photos": card_photos, "country_name": lambda code: COUNTRY_NAMES.get(code, code),
    }


@ui.app_errorhandler(400)
@ui.app_errorhandler(404)
def input_error(error):
    return render_template("error.html", status=error.code, message=error.description), error.code


@ui.app_errorhandler(DatabaseUnavailable)
@ui.app_errorhandler(PyMongoError)
def database_error(_error):
    return render_template("error.html", status=503,
                           message="No se pudo consultar Atlas. Vuelve a intentarlo en unos instantes."), 503


class ExplorerInputError(ValueError):
    """Actionable input feedback generated by the web layer."""


def nearby_args():
    try:
        longitude, latitude = (float(request.args.get(key, "")) for key in ("longitude", "latitude"))
    except ValueError:
        raise ExplorerInputError(LISTING_ERROR_MESSAGES["coordinates"]) from None
    try:
        radius = float(request.args.get("radius", ""))
    except ValueError:
        raise ExplorerInputError(LISTING_ERROR_MESSAGES["radius"]) from None
    return longitude, latitude, radius


@ui.get("/")
def explore():
    db = database()
    nearby = request.args.get("mode") == "nearby"
    options = None
    sort = request.args.get("sort", "id")
    warning = None
    error = None
    result = None
    try:
        options = listings.filter_options(db, country=request.args.get("country") or None)
        filters = filters_from_query()
        try:
            page = requested_page()
        except ValueError:
            raise ExplorerInputError("Introduce un número de página válido.") from None
        if nearby:
            rows = listings.nearby_listings(db, *nearby_args(), filters, limit=24)
            result = {"items": rows, "total": len(rows), "page": 1, "page_size": 24}
        else:
            result = listings.search_listings(db, filters, sort=sort, page=page, page_size=PAGE_SIZE)
            if sort in {"price_asc", "price_desc"} and not (filters.country and filters.market):
                warning = PRICE_ORDER_NOTICE
    except ExplorerInputError as exc:
        error = str(exc)
    except listings.ListingInputError as exc:
        error = LISTING_ERROR_MESSAGES[exc.reason]
    except (ValueError, OverflowError):
        error = "Revisa las opciones de búsqueda e introduce valores válidos para los filtros."
    if options is None:
        options = listings.filter_options(db)
    return render_template(
        "explore.html", options=options, sorts=SORTS, result=result, nearby=nearby,
        filters_active=active_filters(), error=error, sort_warning=warning,
        pages=ceil(result["total"] / result["page_size"]) if result else 0,
    ), 400 if error else 200


@ui.get("/opciones/mercados")
def markets_options():
    try:
        options = listings.filter_options(database(), country=request.args.get("country") or None)
    except ValueError:
        abort(400, description="El país no es válido.")
    return jsonify(options["markets"])


@ui.get("/alojamientos/<listing_id>")
def detail(listing_id):
    try:
        page = requested_page()
        row = listings.get_listing(database(), listing_id, review_page=page, review_page_size=5)
    except ValueError:
        abort(400, description="El identificador o la página de reseñas no son válidos.")
    if row is None:
        abort(404, description="Este alojamiento no está en la muestra.")
    location = (row.get("address") or {}).get("location") or {}
    return render_template("detail.html", listing=row, coordinates=location.get("coordinates"),
                           page=page, pages=ceil(row["stored_review_count"] / 5))


def _label(row):
    name = row["_id"]
    if isinstance(name, dict):
        code = name.get("country")
        return f'{name.get("market") or "Sin mercado"} · {COUNTRY_NAMES.get(code, code) or "Sin país"}'
    if isinstance(name, Decimal128):
        return decimal_text(name)
    return "Sin dato" if name is None or name == "" else str(name)


def chart_data(report):
    charts = []
    for key, title, metric, group in (
        ("markets", "Alojamientos por mercado", "count", "distributions"),
        ("property_types", "Tipos de propiedad", "count", "distributions"),
        ("room_types", "Tipos de habitación", "count", "distributions"),
        ("amenities", "Servicios más frecuentes", "count", "distributions"),
        ("ratings", "Distribución de puntuaciones", "count", "distributions"),
        ("prices", "Distribución de precios históricos", "count", "distributions"),
        ("market_comparisons", "Capacidad media por mercado", "average_capacity", "comparisons"),
        ("market_comparisons", "Puntuación media por mercado", "average_rating", "comparisons"),
        ("property_prices", "Precio histórico medio por tipo de propiedad", "average_price", "comparisons"),
    ):
        if key not in report:
            continue
        rows = report[key]
        labels = [_label(row) for row in rows]
        if key == "ratings":
            names = {"0": "0–59", "60": "60–79", "80": "80–89", "90": "90–100", "outside": "Fuera de rango"}
            labels = [names.get(label, label) for label in labels]
        if key == "prices":
            names = {"0": "0 a menos de 50", "50": "50 a menos de 100", "100": "100 a menos de 200",
                     "200": "200 a menos de 500", "outside": "Fuera de esos tramos"}
            labels = [names.get(label, label) for label in labels]
        values = [row[metric] for row in rows]
        unit = {"average_capacity": "Personas", "average_rating": "Puntos / 100",
                "average_price": "Unidad histórica sin verificar"}.get(metric, "Alojamientos")
        denominator = "rated_count" if metric == "average_rating" else None
        charts.append({
            "title": title, "unit": unit, "group": group,
            "denominator": "Valorados" if denominator else None,
            "table": [{
                "label": label,
                "value": value,
                "sample": row.get(denominator) if denominator else None,
            } for label, value, row in zip(labels, values, rows)],
            "plot": {
                "labels": labels, "unit": unit, "metric": metric,
                "vertical": key == "ratings",
                "values": [float(x.to_decimal()) if isinstance(x, Decimal128) else x for x in values],
            },
        })
    return charts


@ui.get("/mercado")
def dashboard():
    filters = listings.ListingFilters(country=request.args.get("country") or None, market=request.args.get("market") or None)
    try:
        options = listings.filter_options(database(), country=filters.country)
        report = market.analyze_market(database(), filters)
    except ValueError:
        abort(400, description="El país o el mercado no son válidos.")
    return render_template("dashboard.html", options=options, report=report, charts=chart_data(report))


@ui.get("/favoritos")
def favorites():
    try:
        result = saved_listings.list_favorites(database(), page=requested_page(), page_size=PAGE_SIZE)
    except ValueError:
        abort(400, description="La página de favoritos no es válida.")
    pages = ceil(result["total"] / PAGE_SIZE)
    last_page = max(1, pages)
    if result["page"] > last_page:
        return redirect(page_url(last_page))
    return render_template("favorites.html", result=result, pages=pages)


@ui.post("/favoritos/<listing_id>/<action>")
def favorite_action(listing_id, action):
    require_csrf()
    try:
        if action == "guardar":
            saved_listings.save_favorite(database(), listing_id)
            flash("Alojamiento guardado.", "success")
        elif action == "editar":
            found = saved_listings.update_favorite(database(), listing_id, request.form.get("notes", ""))
            flash("Anotación actualizada." if found else "El favorito ya no está disponible.",
                  "success" if found else "info")
        elif action == "eliminar":
            removed = saved_listings.delete_favorite(database(), listing_id)
            flash("Favorito eliminado." if removed else "El favorito ya no está disponible.",
                  "success" if removed else "info")
        else:
            abort(404, description="Esta acción no está disponible.")
    except ListingNotFound:
        flash("El alojamiento ya no está disponible.", "error")
    except ValueError:
        flash("Revisa el identificador y el límite de 1.000 caracteres para la anotación.", "error")
    return redirect(local_return(), code=303)
