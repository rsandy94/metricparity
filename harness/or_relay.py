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

def provider_prefs(only):
    """Host specs like "deepseek" or "deepinfra/fp8" -> OpenRouter provider preferences, fallbacks always off.
    A "/fp8"-style suffix also restricts the quantization."""
    hosts = [h.split("/")[0] for h in only]
    quants = sorted({h.split("/", 1)[1] for h in only if "/" in h})
    p = {"only": hosts, "allow_fallbacks": False}
    if quants: p["quantizations"] = quants
    return p

def ssl_context():
    for k in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
        if os.environ.get(k) and os.path.exists(os.environ[k]):
            return ssl.create_default_context(cafile=os.environ[k])
    return ssl.create_default_context()

class Relay:
    def __init__(self, upstream, key, model, only=None):
        self.upstream, self.key, self.model, self.only = upstream.rstrip("/"), key, model, list(only or [])
        self.ctx = ssl_context() if upstream.startswith("https") else None
        self.log = []          # (path, status) per request
        self.errors = []       # upstream error bodies (first 500 chars), so a failure says why
        self.gen_ids = {}      # OpenRouter X-Generation-Id by its suffix: "gen-<ts>-<suffix>" answers as message "msg_<suffix>"
        self.stream_meta = {}  # message id -> {"provider_name", "total_cost", ...} read from OpenRouter's own response
                               # (message_start.message.provider, final usage.cost): billed cost, available at once, unlike /generation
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
                            d["provider"] = provider_prefs(relay.only)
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
                gid = (resp.headers.get("x-generation-id") if resp.headers else None) or ""
                if gid.startswith("gen-") and status < 400:
                    relay.gen_ids[gid.split("-", 2)[-1]] = gid   # Anthropic-format id is "msg_" + the same suffix
                if status >= 400:
                    err = resp.read()
                    relay.errors.append(err[:500].decode("utf-8", "replace"))
                    import sys; print(f"[or_relay] upstream {status}: {err[:300].decode('utf-8', 'replace')}", file=sys.stderr, flush=True)
                    self.send_response(status); self.send_header("content-type", resp.headers.get("content-type", "application/json"))
                    self.send_header("content-length", str(len(err))); self.end_headers(); self.wfile.write(err); return
                self.send_response(status)
                self.send_header("content-type", resp.headers.get("content-type", "application/json"))
                self.send_header("transfer-encoding", "chunked"); self.end_headers()
                read = getattr(resp, "read1", None) or resp.read
                seen = bytearray()
                while True:
                    chunk = read(65536)
                    if not chunk: break
                    seen += chunk
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk)); self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n"); self.wfile.flush()
                relay._record_meta(bytes(seen), resp.headers.get("content-type", ""))

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def generation_id(self, message_id):
        """OpenRouter's generation id for a message id from the response body; the /generation lookup only accepts the former.
        Keyed by message, so it stays right with several workers sharing one relay. Unknown ids are returned unchanged."""
        return self.gen_ids.get(message_id.split("_", 1)[-1], message_id)

    def _record_meta(self, body, ctype):
        """Read host and billed cost from a forwarded response (SSE stream or plain JSON). Only what OpenRouter reported is kept."""
        try:
            if "event-stream" in ctype:
                objs = []
                for line in body.split(b"\n"):
                    if line.startswith(b"data:"):
                        try: objs.append(json.loads(line[5:].strip()))
                        except ValueError: pass
            else:
                objs = [json.loads(body)]
        except ValueError:
            return
        mid = prov = model = None; usage = {}
        for o in objs:
            if not isinstance(o, dict): continue
            m = o.get("message") if o.get("type") == "message_start" else (o if o.get("type") == "message" else None)
            if isinstance(m, dict):
                mid = m.get("id") or mid; prov = m.get("provider") or prov; model = m.get("model") or model
                usage.update({k: v for k, v in (m.get("usage") or {}).items() if v is not None})
            if o.get("type") == "message_delta":
                usage.update({k: v for k, v in (o.get("usage") or {}).items() if v is not None})
        if mid:
            self.stream_meta[mid] = dict(provider_name=prov, model=model, total_cost=usage.get("cost"),
                                         input_tokens=usage.get("input_tokens"), output_tokens=usage.get("output_tokens"),
                                         is_byok=usage.get("is_byok"))

    def close(self): self.server.shutdown()
