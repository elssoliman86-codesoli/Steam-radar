"""Stdlib HTTP server: serves the built UI + API. Used inside the APK (and for quick local runs)."""
import json
import mimetypes
import os
import secrets
import threading
from http.cookies import SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

from .api import Api
from .db import DB
from .engine import Engine
from .steam import Steam


def make_handler(api, webroot, token):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=webroot, **kw)

        def log_message(self, *a):
            pass

        def _authorised(self):
            c = SimpleCookie(self.headers.get("Cookie", "")).get("sr_token")
            return bool(c) and secrets.compare_digest(c.value, token)

        def _api(self):
            u = urlparse(self.path)
            if not self._authorised():
                return self._json(401, {"error": "Unauthorised"})
            body = {}
            n = int(self.headers.get("Content-Length") or 0)
            if n:
                try:
                    body = json.loads(self.rfile.read(n))
                except ValueError:
                    return self._json(400, {"error": "Invalid JSON"})
            try:
                self._json(*api.dispatch(self.command, u.path, dict(parse_qsl(u.query)), body))
            except Exception as e:  # surface as JSON instead of a dropped connection
                self._json(500, {"error": "Internal error: %s" % type(e).__name__})

        def _json(self, status, obj):
            data = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/auth":
                t = dict(parse_qsl(u.query)).get("t", "")
                if secrets.compare_digest(t, token):
                    self.send_response(302)
                    self.send_header("Set-Cookie", "sr_token=%s; HttpOnly; SameSite=Strict; Path=/" % token)
                    self.send_header("Location", "/")
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
                return self._json(401, {"error": "Unauthorised"})
            if u.path.startswith("/api/"):
                return self._api()
            super().do_GET()

        do_POST = do_PUT = do_PATCH = do_DELETE = lambda self: self._api()

    return Handler


_server = None
_engine = None
_lock = threading.Lock()


def get_engine(data_dir, device):
    global _engine
    with _lock:  # the UI and WorkManager can both ask at startup
        if _engine is None:
            os.makedirs(data_dir, exist_ok=True)
            _engine = Engine(DB(os.path.join(data_dir, "steam_radar.db")), Steam(), env=dict(os.environ), device=device)
        return _engine


def start(data_dir, webroot, device=True, port=47821):
    """Start once per process; returns the URL that signs the WebView in."""
    global _server
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("application/manifest+json", ".webmanifest")
    engine = get_engine(data_dir, device)
    if _server is None:
        token = secrets.token_urlsafe(24)
        handler = make_handler(Api(engine), webroot, token)
        try:  # a stable port keeps the WebView's storage (chosen country, etc.) between launches
            httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
        except OSError:
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        _server = (httpd, token)
    httpd, token = _server
    return "http://127.0.0.1:%d/auth?t=%s" % (httpd.server_address[1], token)


def background_check(data_dir):
    """Called by Android WorkManager: run any due price check, queueing alerts."""
    get_engine(data_dir, True).check_if_due()


def take_notifications(data_dir):
    """Alerts waiting to be shown as Android notifications (JSON). Each is returned once."""
    return json.dumps(get_engine(data_dir, True).take_device_notifications())
