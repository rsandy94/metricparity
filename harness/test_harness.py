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

# openrouter: endpoint + token set, key not under its own name, every model role points at the model under test
out = H.configure("@preset/mp-deepseek", "openrouter", "deepseek_v4_1_flash")
assert out == f"{H.ROOT}/runs/deepseek_v4_1_flash"
e = H.child_env("/srv/mp_runs/sx")
assert e["ANTHROPIC_BASE_URL"] == "https://openrouter.ai/api" and e["ANTHROPIC_AUTH_TOKEN"] == "sk-or-test-not-a-real-key"
assert e["ANTHROPIC_API_KEY"] == "" and "OPENROUTER_API_KEY" not in e and "CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST" not in e
assert all(e[k] == "@preset/mp-deepseek" for k in ("ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL", "ANTHROPIC_SMALL_FAST_MODEL"))
assert "--model" in H.claude_cmd("/x") and H.claude_cmd("/x")[H.claude_cmd("/x").index("--model") + 1] == "@preset/mp-deepseek"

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

# out of OpenRouter credit stops the grid instead of counting as a harness failure
rec = dict(timed_out=False, result_text="API Error: 402 Insufficient credits", terminal_reason="api_error", is_error=True,
           result_subtype="success", init_ok=True, answer=None)
assert H.classify(rec) == ("rate_limited", "rate_limit")
print("harness tests passed")
