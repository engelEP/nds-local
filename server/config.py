"""Process settings. Defaults target melonDS on the same phone."""

from __future__ import annotations

import argparse
import ipaddress
import logging
from pathlib import Path
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from server.db.session import to_database_url

DEFAULT_SUFFIXES = (
    "nintendowifi.net",
    "nintendo.net",
    "gamespy.com",
)

DOWNLOAD_HOST = "dls1.nintendowifi.net"

Port = Annotated[int, Field(ge=0, le=65535)]

_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


class LogSettings(BaseSettings):
    """Process log level. Debug stays off unless ``LOG_LEVEL`` says otherwise."""

    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    log_level: str = "INFO"

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_level(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            return "INFO"
        name = value.strip().upper()
        if name not in _LOG_LEVELS:
            raise ValueError(f"{value} is not a log level")
        return name

    @property
    def level(self) -> int:
        return logging.getLevelNamesMapping()[self.log_level]


def project_env_file() -> Path:
    """The ``.env`` next to the ``server`` package, whatever the working directory is."""
    return Path(__file__).resolve().parents[1] / ".env"


def load_log_settings(env_file: Path | None = None) -> LogSettings:
    """Read ``LOG_LEVEL`` from the environment and, when present, the project ``.env``.

    A missing file leaves the level at INFO, so debug lines stay off.
    ``env_file`` replaces the project file for tests.
    """
    path = project_env_file() if env_file is None else env_file
    if not path.is_file():
        return LogSettings()

    class FileLogSettings(LogSettings):
        model_config = SettingsConfigDict(env_file=path, extra="ignore", frozen=True)

    return FileLogSettings()


class ServerConfig(BaseModel):
    """Where the process listens, and which address the console should use.

    ``bind_host`` is the local interface. ``answer_ip`` is the address written
    into DNS replies. On a phone, melonDS reaches 10.64.0.1 and libslirp
    delivers that traffic to 127.0.0.1, so those two values differ.
    """

    model_config = ConfigDict(frozen=True)

    bind_host: str = "127.0.0.1"
    dns_port: Port = 53
    http_port: Port = 80
    ssl_port: Port = 443
    presence_port: Port = 29900
    search_port: Port = 29901
    available_port: Port = 27900
    gamestats_port: Port = 29920
    admin_host: str = "127.0.0.1"
    """The admin panel has no login, so it listens on this computer only."""
    admin_port: Port = 8080
    web_dir: Path = Path("web/dist")
    answer_ip: str = "10.64.0.1"
    cert_file: Path = Path("certs/server.chain.crt")
    key_file: Path = Path("certs/server.key")
    ssl_proxy: Path = Path("bin/ds_ssl_proxy")
    database: Annotated[str, BeforeValidator(to_database_url)] = "sqlite:///data/nds.sqlite"
    down: bool = False
    dns_suffixes: tuple[str, ...] = DEFAULT_SUFFIXES

    @field_validator("bind_host", "answer_ip", "admin_host")
    @classmethod
    def _check_ipv4(cls, value: str) -> str:
        try:
            return str(ipaddress.IPv4Address(value))
        except ipaddress.AddressValueError as exc:
            raise ValueError(f"{value} is not an IPv4 address") from exc

    @property
    def service_host(self) -> str:
        return DOWNLOAD_HOST


def parse_args(argv: list[str] | None = None) -> ServerConfig:
    """Build the config from command line flags. Omitted flags keep the model defaults."""
    parser = argparse.ArgumentParser(
        prog="nds-local",
        description=(
            "Answer a melonDS Nintendo DS session from this machine. "
            "DNS replies send Nintendo hostnames to --answer-ip."
        ),
        argument_default=argparse.SUPPRESS,
    )
    flags: dict[str, str] = {}

    def add(flag: str, field: str, **options: Any) -> None:
        flags[field] = flag
        parser.add_argument(flag, dest=field, **options)

    add(
        "--bind",
        "bind_host",
        metavar="BIND",
        help="Local IPv4 address to listen on. Use 0.0.0.0 to accept other machines.",
    )
    add("--dns-port", "dns_port", type=int)
    add("--http-port", "http_port", type=int)
    add("--ssl-port", "ssl_port", type=int)
    add("--presence-port", "presence_port", type=int)
    add("--search-port", "search_port", type=int)
    add("--available-port", "available_port", type=int)
    add("--gamestats-port", "gamestats_port", type=int)
    add(
        "--admin-bind",
        "admin_host",
        metavar="BIND",
        help="Local IPv4 address of the admin panel. It has no login.",
    )
    add("--admin-port", "admin_port", type=int)
    add(
        "--answer-ip",
        "answer_ip",
        help="A-record returned to the console. Use 10.64.0.1 when this process runs on the phone.",
    )
    add(
        "--cert",
        "cert_file",
        metavar="CERT",
        help="PEM chain presented to the console on the SSL port.",
    )
    add("--key", "key_file", metavar="KEY", help="Private key for --cert.")
    add("--ssl-proxy", "ssl_proxy", help="SSLv3 proxy built by ssl/build-proxy.sh.")
    add("--down", "down", action="store_true", help="Undo one schema revision and exit.")
    add(
        "--database",
        "database",
        help=(
            "SQLite file path, or a database URL such as "
            "postgresql+psycopg://user:pass@host:5432/nds."
        ),
    )
    args = parser.parse_args(argv)
    try:
        return ServerConfig(**vars(args))
    except ValidationError as exc:
        error = exc.errors()[0]
        reason = error["msg"].removeprefix("Value error, ")
        flag = flags[str(error["loc"][0])]
        parser.error(f"argument {flag}: invalid value {error['input']!r}: {reason}")
