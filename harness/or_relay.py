"""Local relay between Claude Code (inside the sandbox) and OpenRouter (outside).

Why: in a Claude cloud session, Claude Code's own requests to OpenRouter came back 401 even though the same key works
from curl (PR 6 smoke test + diagnostic, 2026-12-14). Claude Code sends the right Bearer token to the configured base URL
(checked offline against a local fake endpoint), so the request is altered on the way out of the cloud session. The relay
makes the upstream call itself, like curl does, with only plain headers.

What it does for every request from Claude Code:
  - replaces the model with the pinned model slug (no OpenRouter preset needed)
  - adds provider routing {"only": [<host>], "allow_fallbacks": false} so exactly one host may serve it
  - authenticates with OPENROUTER_API_KEY, which therefore never enters the sandbox
  - streams the response back unchanged
Binds to 127.0.0.1 only. The sandbox shares the network namespace, so Claude Code reaches it at http://127.0.0.1:<port>.
"""
import http.server, json, os, ssl, threading, urllib.request, urllib.error

PASS_HEADERS = ("content-type", "anthropic-version", "accept")

def ssl_context():
    for k in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
        if os.environ.get(k) and os.path.exists(os.environ[k]):
            return ssl.create_default_context(cafile=os.environ[k])
    return ssl.create_default_context()

class Relay:
    def __init__(self, upstream, key, model, only=None):
        self.upstream, self.key, self.model, self.only = upstream.rstrip("/"), key, model, list(only or [])
        self.ctx = ssl_context() if upstream.startswith("https") else None
        self.log = []          # (path, status) per request, for tests
        relay = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *a): pass
            def do_GET(self): self._forward(None)
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("content-length") or 0))
                if body:
                    try:
                        d = json.loads(body)
                        d["model"] = relay.model
                        if relay.only:
                            d["provider"] = {"only": relay.only, "allow_fallbacks": False}
                        body = json.dumps(d).encode()
                    except ValueError:
                        pass
                self._forward(body)
            def _forward(self, body):
                hdrs = {k: v for k, v in self.headers.items() if k.lower() in PASS_HEADERS}
                hdrs["Authorization"] = f"Bearer {relay.key}"
                req = urllib.request.Request(relay.upstream + self.path, data=body, headers=hdrs, method=self.command)
                try:
                    resp = urllib.request.urlopen(req, timeout=600, context=relay.ctx)
                    status = resp.status
                except urllib.error.HTTPError as e:
                    resp, status = e, e.code
                except Exception as e:  # noqa: BLE001 — network failure goes back to Claude Code as a 502
                    msg = json.dumps({"type": "error", "error": {"type": "api_error", "message": f"relay: {type(e).__name__}: {e}"[:300]}}).encode()
                    relay.log.append((self.path, 502))
                    self.send_response(502); self.send_header("content-type", "application/json")
                    self.send_header("content-length", str(len(msg))); self.end_headers(); self.wfile.write(msg); return
                relay.log.append((self.path, status))
                self.send_response(status)
                self.send_header("content-type", resp.headers.get("content-type", "application/json"))
                self.send_header("transfer-encoding", "chunked"); self.end_headers()
                read = getattr(resp, "read1", None) or resp.read
                while True:
                    chunk = read(65536)
                    if not chunk: break
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk)); self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n"); self.wfile.flush()

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self): self.server.shutdown()
