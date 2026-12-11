"""Flask application factory for the local web interface."""

import weakref
from secrets import token_hex

from flask import Flask

from app.config import MongoSettings
from app.db import DatabaseUnavailable, Mongo
from app.web import ui


def create_app(settings: MongoSettings | None = None, *, mongo: Mongo | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(SECRET_KEY=token_hex(32), SESSION_COOKIE_SAMESITE="Lax",
                            TRUSTED_HOSTS=["127.0.0.1", "localhost", "[::1]"],
                            MAX_CONTENT_LENGTH=64 * 1024)
    app.register_blueprint(ui)
    connection = mongo if mongo is not None else Mongo(
        settings if settings is not None else MongoSettings.from_env()
    )
    app.extensions["mongo"] = connection
    # The pooled client outlives requests. Close it when the application is
    # collected or the process exits, whichever occurs first.
    weakref.finalize(app, connection.close)

    @app.get("/health")
    def health():
        try:
            connection.ping()
        except DatabaseUnavailable:
            return {"status": "unavailable"}, 503
        return {"status": "ok"}

    return app
