# Qwen 3.8 Flash: OpenRouter host (runbook steps 0 and 0b), 2026-12-14

Model slug: `qwen/qwen3.8-flash` (confirmed by the step 0 preflight).

## Step 0: endpoints listed by OpenRouter (provider_name, tag, quantization)
```
qwen/qwen3.8-flash
Alibaba alibaba/us-east-1 unknown
Featherless featherless/fp8 fp8
Alibaba alibaba unknown
```
The model's own lab (Alibaba) is offered. deepinfra/fp8, together and fireworks were not listed.

## Step 0b: host probe output
`python harness/or_probe.py qwen/qwen3.8-flash alibaba deepinfra/fp8 together fireworks`
```
alibaba: 200 id=msg_4S3T1n6oqPfyZWBicK3L provider=Alibaba tool_calls=[]
CHOSEN HOST: alibaba
```
ONLY = `alibaba`, fallbacks off.

Note: the probe's reply had no tool call (`tool_calls=[]`). The probe accepts any HTTP 200, and its 32-token limit
may be too short for this model to emit a tool call. Tool use is actually checked by the smoke test (step 1).
