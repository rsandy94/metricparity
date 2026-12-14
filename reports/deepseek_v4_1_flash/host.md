# OpenRouter hosts for deepseek/deepseek-v4.1-flash-1017

Refreshed 2026-12-14 with runbook step 0. Pinned host for the run: `deepinfra/fp8` (CHOSEN HOST from step 0b; --or-only deepinfra/fp8, fallbacks off).

## Step 0: host list (provider, tag, quantization)

```
deepseek/deepseek-v4.1-flash-1017
Relace relace/prime fp4
Sail Research sail-research/fp4/us fp4
Sail Research sail-research/fp4 fp4
Wafer wafer/us mxfp4
Particle AI particle-ai/us/flex unknown
Ambient ambient/fp4 fp4
Cohere cohere/fp8 fp8
Pearl Research pearl-research/fp4 fp4
Particle AI particle-ai/us unknown
Tenstorrent tenstorrent/fp8 fp8
ModelRun modelrun/fp4 fp4
Morph morph/fp8 fp8
Wafer wafer/mxfp4 mxfp4
Fireworks fireworks/spot/flex unknown
Pareto Inference pareto-inference/fp8 fp8
StepFun stepfun/fp8 fp8
StreamLake streamlake/fp8 fp8
Cloudflare cloudflare unknown
DeepInfra deepinfra/fp8/flex fp8
Baidu baidu/fp8 fp8
Relace relace/fp4 fp4
InferenceNet inference-net/us fp8
InferenceNet inference-net/fp8 fp8
Particle AI particle-ai/global unknown
DeepInfra deepinfra/fp8 fp8
Reka reka unknown
PrimaLabs primalabs unknown
River river unknown
Fireworks fireworks/flex unknown
Fireworks fireworks/spot unknown
SiliconFlow siliconflow/fp8 fp8
DeepSeek deepseek unknown
Makora makora/fp8 fp8
Alibaba alibaba unknown
Venice venice/fp8 fp8
Inceptron inceptron/fp4 fp4
Doubleword doubleword/fp8 fp8
PrimeIntellect primeintellect unknown
DigitalOcean digitalocean unknown
Together together/spot unknown
Ionstream ionstream unknown
Crusoe crusoe/fp8 fp8
Fireworks fireworks/us/spot unknown
Featherless featherless/fp8 fp8
BaseTen baseten unknown
Modal modal unknown
Google google-vertex/global unknown
Nebius nebius/fp4 fp4
CoreWeave coreweave/fp8 fp8
Near AI near-ai unknown
Mistral mistral/fp8 fp8
Together together unknown
Fireworks fireworks unknown
Parasail parasail/fp8 fp8
Together together/us unknown
Fireworks fireworks/us unknown
Modal modal/fast unknown
Crusoe crusoe/fp8/fast fp8
Particle AI particle-ai/us/fast unknown
Together together/fast unknown
Morph morph/fast fp8
BaseTen baseten/fast unknown
Fireworks fireworks/ultrafast unknown
```

## Step 0b: probe output

```
python harness/or_probe.py deepseek/deepseek-v4.1-flash-1017 deepseek deepinfra/fp8 nebius/fp8 parasail/fp8 crusoe/fp8
deepseek: 404 {"type":"error","error":{"type":"not_found_error","message":"0 endpoints out of 1 requested are available matching your guardrail restrictions and data policy. We removed them for the following reasons (an endpoint may have matched multiple reasons):\nPaid model training violation (account settings)
deepinfra/fp8: 200 id=msg_p57FE5eH39stZ6W0QA3l provider=DeepInfra tool_calls=['submit_answer']
CHOSEN HOST: deepinfra/fp8
```
