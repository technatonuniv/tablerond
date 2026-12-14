"""Direct connections shared by web attachments and fixed HTTPS provider endpoints."""
from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import sys
import threading
import time

_DNS_SLOTS = threading.BoundedSemaphore(16)


def remaining(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("page download timed out")
    return left


def public_addresses(host: str, port: int | None, deadline: float) -> list:
    # getaddrinfo has no portable per-call timeout. A stalled resolver must not occupy a request forever
    # or grow an unbounded pool of threads. DNS workers never open a network connection themselves.
    if not host or "%" in host:
        raise ValueError("bad URL")
    if not _DNS_SLOTS.acquire(blocking=False):
        raise ValueError("too many pending name lookups")
    done = threading.Event()
    infos = []

    def resolve():
        try:
            infos.extend(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        except (OSError, UnicodeError):
            pass
        finally:
            _DNS_SLOTS.release()
            done.set()

    threading.Thread(target=resolve, daemon=True).start()
    if not done.wait(remaining(deadline)):
        raise TimeoutError("name lookup timed out")
    if not infos:
        raise ValueError("cannot resolve web address")
    for info in infos:
        address = ipaddress.ip_address(info[4][0].split("%")[0])
        if not address.is_global or address.is_multicast or address.is_reserved:
            raise ValueError("only public web addresses can be attached")
    return infos


def _public_socket(host: str, port: int, deadline: float) -> socket.socket:
    # Only connect to a numeric address checked in this exact resolution, even after a redirect.
    error = None
    for family, kind, proto, _, address in public_addresses(host, port, deadline):
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(remaining(deadline))
            sock.connect(address)
            return sock
        except OSError as exc:
            sock.close()
            error = exc
    raise error or OSError("cannot connect")


def public_connection(parsed, deadline: float):
    secure = parsed.scheme == "https"
    port = parsed.port or (443 if secure else 80)
    host = parsed.hostname.encode("idna").decode("ascii")
    conn = http.client.HTTPConnection(host, port, timeout=remaining(deadline))
    sock = _public_socket(host, port, deadline)
    try:
        if secure:
            sock.settimeout(remaining(deadline))
            context = ssl.create_default_context()
            if sys.platform == "darwin" and getattr(sys, "frozen", False):
                # The bundled OpenSSL cannot rely on a separate Python installation's CA directory.
                from .config import HOME
                context.load_verify_locations(cafile=str(HOME / "cacert.pem"))
            sock = context.wrap_socket(sock, server_hostname=host)
        conn.sock = sock
        # HTTPConnection with an already connected, verified socket. Never let it resolve a name on its own.
        conn.auto_open = False
        return conn
    except BaseException:
        sock.close()
        raise


def interrupt(sock: socket.socket) -> None:
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
