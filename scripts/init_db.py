"""Prepare and verify the application's database resources."""

import sys

from pymongo.errors import PyMongoError

from app.config import ConfigurationError, MongoSettings
from app.db import DatabaseUnavailable, Mongo
from app.favorites import InitializationError, ensure_resources


def main():
    try:
        with Mongo(MongoSettings.from_env()) as mongo:
            mongo.ping()
            ensure_resources(mongo.database)
    except (ConfigurationError, DatabaseUnavailable, InitializationError) as error:
        print(str(error), file=sys.stderr)
        return 1
    except PyMongoError as error:
        print(f"Inicialización interrumpida ({type(error).__name__}, código {getattr(error, 'code', None)}).",
              file=sys.stderr)
        return 1
    print("Colección favorites, validador e índice único verificados.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
