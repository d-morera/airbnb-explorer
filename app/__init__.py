"""Flask application factory and the initial health endpoint."""

import weakref

from flask import Flask

from app.config import MongoSettings
from app.db import DatabaseUnavailable, Mongo


def create_app(settings: MongoSettings | None = None, *, mongo: Mongo | None = None) -> Flask:
    app = Flask(__name__)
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
