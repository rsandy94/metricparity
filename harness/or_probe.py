"""Pick the OpenRouter host for a model before the smoke test (runbook step 0b).

For each candidate host, in the fixed order given, sends ONE tiny tool-use request (the same shape Claude Code sends:
Anthropic Messages format with a tool and tool_choice auto, max_tokens 32), pinned to that host with fallbacks off.
Prints the HTTP status, OpenRouter's error text if any, and the host that served it. The first host that returns 200
is the one to pass as --or-only. Cost: a fraction of a cent per candidate tried. No benchmark question is sent.
Usage: python harness/or_probe.py <model slug> <host> [<host> ...]     e.g. deepseek deepinfra/fp8 nebius/fp8
"""
import json, os, sys, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from or_relay import provider_prefs, ssl_context

BASE = "https://openrouter.ai/api/v1/messages"
model, hosts = sys.argv[1], sys.argv[2:]
key = os.environ["OPENROUTER_API_KEY"]
tool = {"name": "submit_answer", "description": "Submit a number.", "input_schema": {"type": "object", "properties": {"value": {"type": "number"}}, "required": ["value"]}}
chosen = None
for h in hosts:
    body = {"model": model, "max_tokens": 32, "tools": [tool], "tool_choice": {"type": "auto"},
            "messages": [{"role": "user", "content": "Call submit_answer with value 2."}], "provider": provider_prefs([h])}
    req = urllib.request.Request(BASE, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {key}", "content-type": "application/json", "anthropic-version": "2023-06-01"})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=120, context=ssl_context()))
        used = [b.get("name") for b in d.get("content", []) if b.get("type") == "tool_use"]
        print(f"{h}: 200 id={d.get('id')} provider={d.get('provider')} tool_calls={used}")
        if chosen is None: chosen = h
    except urllib.error.HTTPError as e:
        print(f"{h}: {e.code} {e.read()[:300].decode('utf-8', 'replace')}")
    if chosen: break
print("CHOSEN HOST:", chosen or "none (stop and ask Sandeep)")
sys.exit(0 if chosen else 1)
