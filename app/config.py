"""Configuration and private credential resolution for Atlas."""

import os
import re
import sys
from dataclasses import dataclass, field
from typing import Mapping

from app.keychain import read_generic_password


class ConfigurationError(RuntimeError):
    """Configuration failure safe to display."""


@dataclass(frozen=True)
class MongoSettings:
    host: str
    username: str
    database: str = "sample_airbnb"
    timeout_ms: int = 8000
    password: str | None = field(default=None, repr=False)

    def __post_init__(self):
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*\.)+mongodb\.net", self.host, re.ASCII):
            raise ConfigurationError("Indica un host SRV de Atlas sin URI ni credenciales.")
        if not self.username.strip():
            raise ConfigurationError("El usuario de MongoDB es obligatorio.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", self.database):
            raise ConfigurationError("El nombre de la base de datos no es válido.")
        if not 1000 <= self.timeout_ms <= 60000:
            raise ConfigurationError("El tiempo de espera debe estar entre 1000 y 60000 ms.")
        if self.password == "":
            raise ConfigurationError("La contraseña configurada está vacía.")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None):
        values = os.environ if env is None else env
        try:
            timeout = int(values.get("AIRBNB_MONGO_TIMEOUT_MS", "8000"))
        except ValueError:
            raise ConfigurationError("El tiempo de espera debe ser un entero en ms.") from None
        return cls(
            host=values.get("AIRBNB_MONGO_HOST", ""),
            username=values.get("AIRBNB_MONGO_USERNAME", "airbnb-explorer"),
            database=values.get("AIRBNB_MONGO_DATABASE", "sample_airbnb"),
            timeout_ms=timeout,
            password=values.get("AIRBNB_MONGO_PASSWORD"),
        )

    def resolve_password(self) -> str:
        if self.password is not None:
            return self.password
        if sys.platform != "darwin" or self.username != "airbnb-explorer":
            raise ConfigurationError("Configura la contraseña mediante AIRBNB_MONGO_PASSWORD.")
        try:
            data = read_generic_password("Airbnb Explorer MongoDB Atlas", self.username)
        except OSError:
            raise ConfigurationError("No se pudo leer la credencial privada del Llavero.") from None
        if not data:
            raise ConfigurationError("La credencial privada del proyecto no está disponible.")
        try:
            return data.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            raise ConfigurationError("La credencial del Llavero debe ser texto UTF-8 válido.") from None
