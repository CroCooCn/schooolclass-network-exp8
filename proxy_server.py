"""Simple caching web proxy for Computer Networks lab 08.

Usage examples:
    python proxy_server.py
    http://127.0.0.1:8080/www.example.com/
    http://127.0.0.1:8080/http://www.example.com/index.html
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import posixpath
import sys
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterable
from urllib.parse import quote, unquote, urlsplit, urlunsplit


HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "proxy-connection",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}


@dataclass(frozen=True)
class CachedResponse:
    status: int
    reason: str
    headers: list[tuple[str, str]]
    body: bytes


def canonicalize_target(raw_target: str) -> str:
    """Convert a browser request target into a canonical absolute URL."""

    target = unquote(raw_target.strip())
    if target.startswith("/"):
        target = target[1:]

    if not target:
        raise ValueError("empty target")

    # Support /http://host/path and the PPT style /www.example.com/path.
    if not target.startswith(("http://", "https://")):
        target = "http://" + target

    parsed = urlsplit(target)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"unsupported scheme: {parsed.scheme}")
    if not parsed.hostname:
        raise ValueError("target host is missing")

    hostname = parsed.hostname.lower()
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"{hostname}{port}"
    path = parsed.path or "/"

    # quote keeps URLs with Chinese paths or spaces valid for upstream servers.
    safe_path = quote(posixpath.normpath(path), safe="/%")
    if path.endswith("/") and not safe_path.endswith("/"):
        safe_path += "/"

    return urlunsplit((parsed.scheme.lower(), netloc, safe_path, parsed.query, ""))


def cache_paths(cache_dir: Path, url: str) -> tuple[Path, Path]:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
    return cache_dir / f"{digest}.json", cache_dir / f"{digest}.body"


def load_from_cache(cache_dir: Path, url: str) -> CachedResponse | None:
    meta_path, body_path = cache_paths(cache_dir, url)
    if not meta_path.exists() or not body_path.exists():
        return None

    try:
        with meta_path.open("r", encoding="utf-8") as meta_file:
            meta = json.load(meta_file)
        with body_path.open("rb") as body_file:
            body = body_file.read()
    except (OSError, json.JSONDecodeError):
        return None

    headers = [(str(name), str(value)) for name, value in meta.get("headers", [])]
    return CachedResponse(
        status=int(meta.get("status", HTTPStatus.OK)),
        reason=str(meta.get("reason", HTTPStatus.OK.phrase)),
        headers=headers,
        body=body,
    )


def save_to_cache(cache_dir: Path, url: str, response: CachedResponse) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    meta_path, body_path = cache_paths(cache_dir, url)
    meta = {
        "url": url,
        "status": response.status,
        "reason": response.reason,
        "headers": response.headers,
    }

    with body_path.open("wb") as body_file:
        body_file.write(response.body)
    with meta_path.open("w", encoding="utf-8") as meta_file:
        json.dump(meta, meta_file, ensure_ascii=False, indent=2)


def filtered_request_headers(
    original_headers: Iterable[tuple[str, str]], host: str
) -> dict[str, str]:
    headers: dict[str, str] = {}
    for name, value in original_headers:
        if name.lower() in HOP_BY_HOP_HEADERS or name.lower() == "host":
            continue
        headers[name] = value

    headers["Host"] = host
    headers["Connection"] = "close"
    return headers


def filtered_response_headers(
    original_headers: Iterable[tuple[str, str]]
) -> list[tuple[str, str]]:
    headers: list[tuple[str, str]] = []
    for name, value in original_headers:
        lower_name = name.lower()
        if lower_name in HOP_BY_HOP_HEADERS or lower_name == "content-length":
            continue
        headers.append((name, value))
    return headers


def fetch_from_origin(
    url: str, incoming_headers: Iterable[tuple[str, str]], timeout: float
) -> CachedResponse:
    parsed = urlsplit(url)
    assert parsed.hostname is not None

    connection_class = (
        http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    )
    port = parsed.port
    host_header = parsed.hostname if port is None else f"{parsed.hostname}:{port}"
    path = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
    headers = filtered_request_headers(incoming_headers, host_header)

    connection = connection_class(parsed.hostname, port=port, timeout=timeout)
    try:
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        body = response.read()
        return CachedResponse(
            status=response.status,
            reason=response.reason,
            headers=filtered_response_headers(response.getheaders()),
            body=body,
        )
    finally:
        connection.close()


class ProxyRequestHandler(BaseHTTPRequestHandler):
    server_version = "CourseProxy/1.0"
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        if self.path in {"/", ""}:
            self.send_usage()
            return

        try:
            url = canonicalize_target(self.path)
        except ValueError as exc:
            self.send_error(HTTPStatus.BAD_REQUEST, str(exc))
            return

        cached = load_from_cache(self.server.cache_dir, url)
        if cached is not None:
            self.respond(cached, cache_state="HIT")
            self.log_message("cache HIT %s", url)
            return

        try:
            response = fetch_from_origin(url, self.headers.items(), self.server.timeout)
        except OSError as exc:
            self.send_error(HTTPStatus.BAD_GATEWAY, f"origin request failed: {exc}")
            return

        # Cache successful and redirect responses. Server errors are returned only.
        if response.status < 500:
            save_to_cache(self.server.cache_dir, url, response)

        self.respond(response, cache_state="MISS")
        self.log_message("cache MISS %s -> %s", url, response.status)

    def do_CONNECT(self) -> None:
        self.send_error(
            HTTPStatus.NOT_IMPLEMENTED,
            "CONNECT tunnel is not supported; use /http://host/path style URLs",
        )

    def do_HEAD(self) -> None:
        self.send_error(HTTPStatus.METHOD_NOT_ALLOWED, "only GET is supported")

    def do_POST(self) -> None:
        self.send_error(HTTPStatus.METHOD_NOT_ALLOWED, "only GET is supported")

    def respond(self, response: CachedResponse, cache_state: str) -> None:
        self.send_response(response.status, response.reason)
        for name, value in response.headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(response.body)))
        self.send_header("X-Proxy-Cache", cache_state)
        self.end_headers()
        self.wfile.write(response.body)

    def send_usage(self) -> None:
        body = (
            "Simple caching proxy is running.\n\n"
            "Open one of these URLs in a browser:\n"
            "  http://127.0.0.1:8080/www.example.com/\n"
            "  http://127.0.0.1:8080/http://www.example.com/index.html\n"
        ).encode("utf-8")
        response = CachedResponse(
            status=HTTPStatus.OK,
            reason=HTTPStatus.OK.phrase,
            headers=[("Content-Type", "text/plain; charset=utf-8")],
            body=body,
        )
        self.respond(response, cache_state="BYPASS")


class ProxyServer(ThreadingHTTPServer):
    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
        cache_dir: Path,
        timeout: float,
    ) -> None:
        super().__init__(server_address, handler_class)
        self.cache_dir = cache_dir
        self.timeout = timeout


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run a simple caching HTTP proxy.")
    parser.add_argument("--host", default="127.0.0.1", help="listening host")
    parser.add_argument("--port", type=int, default=8080, help="listening port")
    parser.add_argument(
        "--cache-dir",
        default="cache",
        help="directory used to store cached response metadata and bodies",
    )
    parser.add_argument("--timeout", type=float, default=10.0, help="origin timeout")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    cache_dir = Path(args.cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)

    server = ProxyServer(
        (args.host, args.port),
        ProxyRequestHandler,
        cache_dir=cache_dir,
        timeout=args.timeout,
    )

    print(f"Proxy server listening on http://{args.host}:{args.port}/")
    print(f"Cache directory: {os.path.abspath(cache_dir)}")
    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping proxy server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
