#!/usr/bin/env python3
"""HOCKEY+ browser edition server (standard library only).

Serves the static web/ app and relays WebSocket messages between a host and
one challenger in each 4-character room.  Browsers cannot open raw LAN
sockets, so this small room server replaces the desktop edition's TCP server.

    python web_server.py
    python web_server.py --port 8080

Then open http://127.0.0.1:8080/ (or the printed Network URL on another
device connected to the same Wi-Fi / LAN).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import os
import secrets
import socket
import struct
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(ROOT_DIR, "web")
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_FRAME = 128 * 1024
ROOM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ROOM_MAX_AGE = 6 * 60 * 60


def local_ip_addresses():
    """Best-effort IPv4 addresses of this machine (primary first)."""
    found = []

    def add(ip):
        if ip and not ip.startswith("127.") and ip not in found:
            found.append(ip)

    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("8.8.8.8", 80))
            add(probe.getsockname()[0])
        finally:
            probe.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass
    return found or ["127.0.0.1"]


def clean_name(value, fallback="PLAYER"):
    text = "".join(ch for ch in str(value or "") if ch.isprintable()).strip()
    return (text or fallback)[:24]


def clean_code(value):
    text = "".join(ch for ch in str(value or "").upper() if ch.isalnum())
    return text[:4]


class WebSocketClosed(Exception):
    pass


class WebSocketConn:
    """Minimal RFC 6455 server connection over BaseHTTPRequestHandler streams."""

    def __init__(self, rfile, wfile):
        self.rfile = rfile
        self.wfile = wfile
        self.lock = threading.Lock()
        self.closed = False

    def _read_exact(self, count):
        data = self.rfile.read(count)
        if data is None or len(data) < count:
            raise WebSocketClosed()
        return data

    def read_text(self):
        """Return the next text message, or None when the client closes."""
        fragments = []
        while True:
            try:
                first, second = self._read_exact(2)
            except (WebSocketClosed, OSError, ValueError):
                return None
            fin = bool(first & 0x80)
            opcode = first & 0x0F
            masked = bool(second & 0x80)
            length = second & 0x7F
            try:
                if length == 126:
                    length = struct.unpack("!H", self._read_exact(2))[0]
                elif length == 127:
                    length = struct.unpack("!Q", self._read_exact(8))[0]
                if length > MAX_FRAME:
                    return None
                mask = self._read_exact(4) if masked else None
                payload = self._read_exact(length) if length else b""
            except (WebSocketClosed, OSError, struct.error):
                return None
            if mask:
                payload = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))

            if opcode == 0x8:          # close
                self.send_frame(0x8, payload[:2] if len(payload) >= 2 else b"")
                return None
            if opcode == 0x9:          # ping -> pong
                self.send_frame(0xA, payload)
                continue
            if opcode == 0xA:          # pong
                continue
            if opcode in (0x1, 0x2):
                fragments = [payload]
                if fin:
                    if opcode == 0x1:
                        return payload.decode("utf-8", "replace")
                    continue
            elif opcode == 0x0:        # continuation
                if not fragments:
                    return None
                fragments.append(payload)
                if fin:
                    raw = b"".join(fragments)
                    return raw.decode("utf-8", "replace")
            else:
                return None

    def send_frame(self, opcode, payload=b""):
        if self.closed:
            return
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header.append(length)
        elif length < 65536:
            header.append(126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(127)
            header.extend(struct.pack("!Q", length))
        with self.lock:
            if self.closed:
                return
            try:
                self.wfile.write(bytes(header) + payload)
                self.wfile.flush()
            except OSError:
                self.closed = True

    def send_json(self, obj):
        try:
            payload = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError):
            return
        self.send_frame(0x1, payload)

    def close(self):
        self.closed = True


class Peer:
    def __init__(self, ws):
        self.ws = ws
        self.name = ""
        self.room = None

    def send(self, obj):
        self.ws.send_json(obj)


class Room:
    def __init__(self, code, host):
        self.code = code
        self.host = host
        self.joiner = None
        self.started = False
        self.created = time.monotonic()
        self.last_activity = self.created


class RoomServer:
    """Thread-safe registry of 2-player rooms plus message relay."""

    def __init__(self):
        self.lock = threading.RLock()
        self.rooms = {}

    def _new_code(self):
        for _ in range(200):
            code = "".join(secrets.choice(ROOM_ALPHABET) for _ in range(4))
            if code not in self.rooms:
                return code
        raise RuntimeError("No free room codes")

    def _prune(self):
        cutoff = time.monotonic() - ROOM_MAX_AGE
        stale = [code for code, room in self.rooms.items()
                 if room.joiner is None and room.last_activity < cutoff]
        for code in stale:
            del self.rooms[code]

    def handle_message(self, peer, msg):
        kind = msg.get("t")
        if peer.room is None:
            if kind == "create":
                self._create(peer, msg)
            elif kind == "join":
                self._join(peer, msg)
            return

        # Everything after create/join is relayed unchanged to the other peer.
        with self.lock:
            room = peer.room
            if room is None:
                return
            other = room.joiner if peer is room.host else room.host
            room.last_activity = time.monotonic()
        if other is not None:
            other.send(msg)

    def _create(self, peer, msg):
        with self.lock:
            self._prune()
            code = self._new_code()
            peer.name = clean_name(msg.get("name"), "HOST")
            room = Room(code, peer)
            peer.room = room
            self.rooms[code] = room
        peer.send({"t": "room", "code": code, "role": "host", "name": peer.name})

    def _join(self, peer, msg):
        code = clean_code(msg.get("code"))
        error = None
        with self.lock:
            room = self.rooms.get(code)
            if room is None:
                error = "No room with that code. Check the code and try again."
            elif room.joiner is not None:
                error = "That room already has two players."
            elif room.host is None or room.host.ws.closed:
                error = "That host is no longer available."
            else:
                peer.name = clean_name(msg.get("name"), "CHALLENGER")
                peer.room = room
                room.joiner = peer
                room.started = True
                room.last_activity = time.monotonic()
                host = room.host
        if error is not None:
            peer.send({"t": "error", "code": "join_failed", "msg": error})
            return
        host.send({"t": "peer", "name": peer.name})
        peer.send({"t": "start", "code": code, "role": "client",
                   "host": host.name or "HOST"})

    def detach(self, peer, host_left=False):
        """Remove a peer from its room and tell the other player."""
        with self.lock:
            room = peer.room
            peer.room = None
            if room is None:
                return
            other = room.joiner if peer is room.host else room.host
            if self.rooms.get(room.code) is room:
                del self.rooms[room.code]
            if other is not None and other.room is room:
                other.room = None
        if other is not None:
            if peer is room.host:
                other.send({"t": "peer_left", "msg": "The host closed the room."})
            else:
                other.send({"t": "peer_left", "msg": "Opponent disconnected."})


class HockeyHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def __init__(self, address, handler, web_dir=WEB_DIR, verbose=False):
        self.web_dir = os.path.realpath(web_dir)
        self.verbose = verbose
        self.room_server = RoomServer()
        super().__init__(address, handler)
        self.info = {
            "name": socket.gethostname() or "hockey-host",
            "port": self.server_address[1],
            "addresses": local_ip_addresses(),
        }


MIME_OVERRIDES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml; charset=utf-8",
    ".ico": "image/x-icon",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
}


class HockeyRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "HockeyPlusWeb/1.0"

    def log_message(self, fmt, *args):
        if getattr(self.server, "verbose", False):
            sys.stderr.write("[web] " + (fmt % args) + "\n")

    # -- HTTP responses ----------------------------------------------------
    def _send_bytes(self, status, content_type, data, extra_headers=None, head_only=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if not head_only and data:
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_json(self, obj, status=200):
        data = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", data)

    def _send_text(self, status, text):
        self._send_bytes(status, "text/plain; charset=utf-8", text.encode("utf-8"))

    def _serve_static(self, url_path, head_only=False):
        web_dir = self.server.web_dir
        if url_path in ("", "/"):
            url_path = "/index.html"
        try:
            url_path = urllib.parse.unquote(url_path)
        except Exception:
            self._send_text(400, "Bad request")
            return
        relative = url_path.lstrip("/")
        candidate = os.path.realpath(os.path.join(web_dir, relative))
        if not (candidate == web_dir or candidate.startswith(web_dir + os.sep)):
            self._send_text(403, "Forbidden")
            return
        if os.path.isdir(candidate):
            candidate = os.path.join(candidate, "index.html")
        if not os.path.isfile(candidate):
            self._send_text(404, "Not found")
            return
        extension = os.path.splitext(candidate)[1].lower()
        content_type = MIME_OVERRIDES.get(extension) or mimetypes.guess_type(candidate)[0] or "application/octet-stream"
        try:
            with open(candidate, "rb") as handle:
                data = handle.read()
        except OSError:
            self._send_text(404, "Not found")
            return
        self._send_bytes(200, content_type, data, {"Referrer-Policy": "no-referrer"}, head_only=head_only)

    def do_HEAD(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/ws":
            self._send_text(405, "WebSocket endpoint")
            return
        if parsed.path == "/api/info":
            self._send_bytes(200, "application/json; charset=utf-8",
                             json.dumps(self.server.info, separators=(",", ":")).encode("utf-8"), head_only=True)
            return
        self._serve_static(parsed.path, head_only=True)

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/ws":
            self._handle_websocket()
            return
        if parsed.path == "/api/info":
            self._send_json(self.server.info)
            return
        self._serve_static(parsed.path)

    # -- WebSocket upgrade + loop -----------------------------------------
    def _handle_websocket(self):
        if self.headers.get("Upgrade", "").lower() != "websocket":
            self._send_text(426, "Upgrade Required")
            return
        key = self.headers.get("Sec-WebSocket-Key", "").strip()
        if not key:
            self._send_text(400, "Missing Sec-WebSocket-Key")
            return
        try:
            accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode("ascii")).digest()).decode("ascii")
        except (ValueError, UnicodeEncodeError):
            self._send_text(400, "Bad Sec-WebSocket-Key")
            return
        response = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            "Sec-WebSocket-Accept: " + accept + "\r\n"
            "\r\n"
        ).encode("ascii")
        try:
            self.wfile.write(response)
            self.wfile.flush()
        except OSError:
            return
        self.close_connection = True
        ws = WebSocketConn(self.rfile, self.wfile)
        peer = Peer(ws)
        room_server = self.server.room_server
        try:
            while True:
                text = ws.read_text()
                if text is None:
                    break
                try:
                    msg = json.loads(text)
                except (ValueError, TypeError):
                    continue
                if not isinstance(msg, dict):
                    continue
                try:
                    room_server.handle_message(peer, msg)
                except Exception as exc:  # keep one bad peer from killing the server
                    if getattr(self.server, "verbose", False):
                        sys.stderr.write("[ws] message error: %r\n" % (exc,))
        finally:
            ws.close()
            try:
                room_server.detach(peer)
            except Exception:
                pass


def make_server(host="0.0.0.0", port=8080, web_dir=WEB_DIR, verbose=False):
    return HockeyHTTPServer((host, int(port)), HockeyRequestHandler, web_dir=web_dir, verbose=verbose)


def _port_number(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("port must be an integer")
    if not (0 <= number <= 65535):
        raise argparse.ArgumentTypeError("port must be between 0 and 65535")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="web_server.py",
        description="Serve the HOCKEY+ browser game and relay online rooms (no extra dependencies).",
    )
    parser.add_argument("--host", default="0.0.0.0", help="interface to bind (default: 0.0.0.0, all interfaces)")
    parser.add_argument("--port", type=_port_number, default=8080, help="port to listen on (default: 8080)")
    parser.add_argument("--open", action="store_true", help="open the local URL in your default browser")
    parser.add_argument("--verbose", action="store_true", help="log HTTP/WebSocket activity")
    args = parser.parse_args(argv)

    try:
        server = make_server(args.host, args.port, verbose=args.verbose)
    except OSError as exc:
        print("Could not start the HOCKEY+ browser server on port %d: %s" % (args.port, exc), file=sys.stderr)
        if getattr(exc, "errno", None) in (98, 48, 10048):
            next_port = args.port + 1 if args.port < 65535 else 8080
            print("Try another port, for example: python web_server.py --port %d" % next_port, file=sys.stderr)
        return 1

    port = server.server_address[1]
    local_url = "http://127.0.0.1:%d/" % port
    network_urls = ["http://%s:%d/" % (ip, port) for ip in server.info["addresses"] if not ip.startswith("127.")]
    print("HOCKEY+ browser server")
    print("  Local:    %s" % local_url)
    for url in network_urls:
        print("  Network:  %s" % url)
    print("  Sharing:  open the Network URL on devices on the same Wi-Fi / LAN (or use the room link).")
    print("Press Ctrl+C to stop.")
    sys.stdout.flush()
    if args.open:
        try:
            webbrowser.open(local_url)
        except Exception:
            pass
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nStopping HOCKEY+ browser server...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
