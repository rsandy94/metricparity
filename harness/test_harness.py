"""Offline checks for the multi-model harness options (no model calls, no network). Run: python -I harness/test_harness.py"""
import io, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H

os.environ["OPENROUTER_API_KEY"] = "sk-or-test-not-a-real-key"
os.environ["ANTHROPIC_BASE_URL"] = "https://outer-session.example"
os.environ["CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST"] = "1"

# anthropic (pilot default): outer sign-in kept, OpenRouter key never passed in
H.configure("claude-sonnet-5-5", "anthropic", None)
e = H.child_env("/srv/mp_runs/sx")
assert e["ANTHROPIC_BASE_URL"] == "https://outer-session.example" and "OPENROUTER_API_KEY" not in e and "ANTHROPIC_AUTH_TOKEN" not in e
assert H.OUT == f"{H.ROOT}/runs"

# openrouter: Claude Code talks to the local relay; the real key never enters the sandbox env
SLUG = "deepseek/deepseek-v4.1-flash-1017"
out = H.configure(SLUG, "openrouter", "deepseek_v4_1_flash", ["deepseek"])
assert out == f"{H.ROOT}/runs/deepseek_v4_1_flash"
e = H.child_env("/srv/mp_runs/sx")
assert e["ANTHROPIC_BASE_URL"] == H.RELAY.url and e["ANTHROPIC_BASE_URL"].startswith("http://127.0.0.1:")
assert e["ANTHROPIC_AUTH_TOKEN"] == "relay-local-not-a-secret" and "sk-or-test-not-a-real-key" not in json.dumps(e)
assert e["ANTHROPIC_API_KEY"] == "" and "OPENROUTER_API_KEY" not in e and "CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST" not in e
assert "127.0.0.1" in e["NO_PROXY"] and "127.0.0.1" in e["no_proxy"]
assert all(e[k] == SLUG for k in ("ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL", "ANTHROPIC_SMALL_FAST_MODEL"))
assert H.claude_cmd("/x")[H.claude_cmd("/x").index("--model") + 1] == SLUG
assert e["ENABLE_TOOL_SEARCH"] == "false"   # no deferred placeholder tool, which OpenRouter rejects

# relay: rewrites model, pins the host with fallbacks off, swaps in the real key, streams the reply back unchanged
import http.server, threading, urllib.request
seen = {}
class Up(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        seen["body"] = json.loads(self.rfile.read(int(self.headers["content-length"])))
        seen["auth"] = self.headers.get("authorization"); seen["path"] = self.path
        seen["leaked_headers"] = [k for k in self.headers if k.lower().startswith(("x-claude", "x-app", "anthropic-dangerous"))]
        self.send_response(200); self.send_header("content-type", "text/event-stream")
        self.send_header("X-Generation-Id", "gen-1797210041-AbC123"); self.end_headers()
        self.wfile.write(b"event: ping\ndata: {}\n\n" * 3)
up = http.server.HTTPServer(("127.0.0.1", 0), Up); threading.Thread(target=up.serve_forever, daemon=True).start()
from or_relay import Relay
r = Relay(f"http://127.0.0.1:{up.server_address[1]}/api", "sk-or-test-not-a-real-key", SLUG, ["deepseek"])
req = urllib.request.Request(r.url + "/v1/messages?beta=true", method="POST",
      data=json.dumps({"model": "whatever", "max_tokens": 5, "messages": []}).encode(),
      headers={"content-type": "application/json", "authorization": "Bearer relay-local-not-a-secret", "x-claude-remote-container-id": "c", "x-app": "cli"})
body = urllib.request.urlopen(req, timeout=10).read()
assert body == b"event: ping\ndata: {}\n\n" * 3, body
assert seen["path"] == "/api/v1/messages?beta=true" and seen["auth"] == "Bearer sk-or-test-not-a-real-key"
assert seen["body"]["model"] == SLUG and seen["body"]["provider"] == {"only": ["deepseek"], "allow_fallbacks": False}
assert seen["leaked_headers"] == []
# generation id: the relay keeps OpenRouter's X-Generation-Id so the lookup gets gen-<ts>-<x>, not the body's msg_<x>
assert r.generation_id("msg_AbC123") == "gen-1797210041-AbC123" and r.generation_id("msg_other") == "msg_other"
r.close(); up.shutdown()
from or_relay import provider_prefs
assert provider_prefs(["deepinfra/fp8"]) == {"only": ["deepinfra"], "allow_fallbacks": False, "quantizations": ["fp8"]}
assert provider_prefs(["deepseek"]) == {"only": ["deepseek"], "allow_fallbacks": False}

# cost: OpenRouter-billed cost for openrouter runs, Claude Code's figure otherwise; missing stays missing
assert H.run_cost(dict(provider="openrouter", provider_cost_usd=0.004, cost_usd=0.2)) == 0.004
assert H.run_cost(dict(provider="openrouter", provider_cost_usd=None, cost_usd=0.2)) is None
assert H.run_cost(dict(cost_usd=0.03)) == 0.03          # pilot records have no provider field

# generation lookup: parses provider and cost; a failed lookup is logged as failed, not filled in
calls = []
def fake_urlopen(req, timeout=0):
    calls.append(req.full_url)
    if "bad" in req.full_url: raise H.urllib.error.URLError("not found")
    return io.BytesIO(json.dumps({"data": {"provider_name": "DeepSeek", "total_cost": 0.0012, "model": "deepseek/x"}}).encode())
H.urllib.request.urlopen = fake_urlopen; H.time.sleep = lambda s: None
g = H.openrouter_generations(["gen-1", "bad-2"], tries=2)
assert g[0]["ok"] and g[0]["provider_name"] == "DeepSeek" and g[0]["total_cost"] == 0.0012
assert not g[1]["ok"] and "error" in g[1] and len(calls) == 3
assert calls[0].startswith("https://openrouter.ai/api/v1/generation?id=gen-1")

# --or-lookup later: the background thread looks generations up after the session and appends them to a side file;
# the cost counts toward the cap
import tempfile, threading as _th
H.DeferredLookup.DELAY_S = 0; H.SPENT[0] = 0.0; H.COST_CAP = 0.002
_p = os.path.join(tempfile.mkdtemp(), "generations_deferred.jsonl")
_dl = H.DeferredLookup(_p, _th.Lock()); _dl.put("q01__C2__r1", 1, ["gen-1", "gen-2"]); _dl.put("q02__C2__r1", 1, ["bad-3"]); _dl.drain()
_lines = [json.loads(l) for l in open(_p)]
assert _lines[0]["run_id"] == "q01__C2__r1" and _lines[0]["served_by"] == ["DeepSeek"] and _lines[0]["provider_cost_usd"] == 0.0024
assert _lines[1]["provider_cost_usd"] is None and not _lines[1]["generations"][0]["ok"]
assert H.STOP_EVT.is_set()          # 0.0024 >= cap 0.002
H.STOP_EVT.clear(); H.COST_CAP = None; H.SPENT[0] = 0.0

# out of OpenRouter credit stops the grid instead of counting as a harness failure
rec = dict(timed_out=False, result_text="API Error: 402 Insufficient credits", terminal_reason="api_error", is_error=True,
           result_subtype="success", init_ok=True, answer=None)
assert H.classify(rec) == ("rate_limited", "rate_limit")
print("harness tests passed")
