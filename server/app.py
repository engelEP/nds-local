"""Start the DNS and HTTP listeners and block until interrupted."""

from __future__ import annotations

import errno
import logging
import signal
from collections.abc import Callable
from http.server import ThreadingHTTPServer

from server.config import ServerConfig
from server.db.repository import PlayerStore
from server.games import load_games
from server.net.dns import DnsServer, answer_ip_for
from server.net.http import build_http_server
from server.net.listeners import Listener
from server.net.ssl_proxy import start_ssl_proxy
from server.services.account.available import AvailableServer
from server.services.account.nas import NasService
from server.services.account.presence import PresenceServer
from server.services.account.profiles import ProfileDirectory
from server.services.account.search import SearchServer
from server.services.account.sessions import SessionStore
from server.services.downloads import DownloadService
from server.services.gamestats import GamestatsServer

LOGGER = logging.getLogger(__name__)


class BindError(RuntimeError):
    """The operating system refused one of the listening ports."""


def serve(config: ServerConfig) -> None:
    players = PlayerStore(config.database)
    try:
        _serve(config, players)
    finally:
        players.close()


def _serve(config: ServerConfig, players: PlayerStore) -> None:
    games = load_games()
    profiles = ProfileDirectory(players, games)
    sessions = SessionStore()
    nas = NasService(sessions, players, config.service_host)
    downloads = DownloadService(games.catalogs)
    host = config.bind_host

    def resolve(name: str) -> str | None:
        return answer_ip_for(name, config.dns_suffixes, config.answer_ip)

    httpd = _bind(
        "HTTP",
        host,
        config.http_port,
        lambda: build_http_server(host, config.http_port, nas, downloads),
    )
    listeners: list[Listener] = []
    proxy = None

    def listen[T: Listener](label: str, port: int, build: Callable[[], T]) -> T:
        listener = _bind(label, host, port, build)
        listeners.append(listener)
        listener.start()
        return listener

    try:
        dns = listen("DNS", config.dns_port, lambda: DnsServer(host, config.dns_port, resolve))
        presence = listen(
            "presence",
            config.presence_port,
            lambda: PresenceServer(
                host, config.presence_port, sessions, players, profiles, games.friend_games
            ),
        )
        search = listen(
            "search",
            config.search_port,
            lambda: SearchServer(host, config.search_port, players),
        )
        available = listen(
            "available",
            config.available_port,
            lambda: AvailableServer(host, config.available_port),
        )
        gamestats = listen(
            "gamestats",
            config.gamestats_port,
            lambda: GamestatsServer(
                host, config.gamestats_port, players, profiles, sessions, games.record_kinds
            ),
        )
        proxy = start_ssl_proxy(config)
        # SIGINT already raises KeyboardInterrupt. SIGTERM (kill, WSL, a service
        # manager) would otherwise skip this finally and leave the port-443 process.
        # Installed before the listening line so a stop cannot land in between.
        previous_term = signal.signal(signal.SIGTERM, _raise_keyboard_interrupt)
        try:
            LOGGER.info(
                "Listening. DNS %d, HTTP %d, SSL %s, presence %d, search %d, "
                "available %d, gamestats %d",
                dns.address[1],
                httpd.server_address[1],
                "off" if proxy is None else str(config.ssl_port),
                presence.address[1],
                search.address[1],
                available.address[1],
                gamestats.address[1],
            )
            LOGGER.debug("Listening on %s, answers %s", config.bind_host, config.answer_ip)
            httpd.serve_forever()
        except KeyboardInterrupt:
            LOGGER.info("Stopping")
        finally:
            signal.signal(signal.SIGTERM, previous_term)
    finally:
        if proxy is not None:
            proxy.stop()
        _close(httpd, listeners)


def _raise_keyboard_interrupt(_signum: int, _frame: object) -> None:
    raise KeyboardInterrupt


def _bind[T](label: str, host: str, port: int, build: Callable[[], T]) -> T:
    try:
        return build()
    except OSError as exc:
        raise BindError(_explain(label, host, port, exc)) from exc


def _close(httpd: ThreadingHTTPServer, listeners: list[Listener]) -> None:
    for listener in reversed(listeners):
        listener.stop()
    for listener in reversed(listeners):
        # A thread that never started cannot be joined.
        if listener.ident is not None:
            listener.join(timeout=2)
    httpd.server_close()


def _explain(kind: str, host: str, port: int, exc: OSError) -> str:
    if isinstance(exc, PermissionError) or exc.errno == errno.EACCES:
        return (
            f"Cannot listen on {host}:{port} for {kind}. "
            "Ports below 1024 need extra privilege. Termux on an unrooted phone "
            "usually cannot open 53 or 80. Run this program on a computer in the "
            "same network instead: --bind 0.0.0.0 --answer-ip <that computer's LAN address>."
        )
    if exc.errno == errno.EADDRINUSE:
        return f"{kind} port {port} on {host} is already in use."
    return f"Cannot listen on {host}:{port} for {kind}: {exc.strerror or exc}"
