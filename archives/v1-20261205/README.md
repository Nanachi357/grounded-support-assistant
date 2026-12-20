# Grounded Support Assistant

A local support operator demo: a real Ollama model chooses read-only tools, then the server checks structured facts and citations before showing a proposed reply. All orders and policies are synthetic. The operator reviews replies before use.

**[Read the paired evaluation results](docs/results.md)** — rules **16/16**, live model **8/16**, structured only, on the same fixed held-out synthetic set. The model fails the 13/16 structural prerequisite; independent human factuality review is pending. [Actual browser frames and an operator-visible error](docs/demo.md) · [Shuffled A/B review worksheet](docs/factuality-review.html).

## Requirements and external downloads

- Python 3.11+ with SQLite FTS5 (checked at application startup).
- [Ollama](https://docs.ollama.com/windows), available at a configurable URL.
- `qwen3:4b-instruct-2507-q4_K_M` (approximately 2.5 GB model download). Use this explicit non-thinking tag; the short `qwen3:4b` tag resolved to Thinking-2507 on the measured machine. The exact installed digest and byte size are captured by each live smoke report.
- Python dependencies in `requirements.lock.txt`; no model needed for offline tests.

```powershell
cd <project>
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
ollama pull qwen3:4b-instruct-2507-q4_K_M
# Start `ollama serve` in another terminal if it is not already running.
$env:OLLAMA_URL = 'http://localhost:11434'
$env:OLLAMA_MODEL = 'qwen3:4b-instruct-2507-q4_K_M'
$env:OLLAMA_NUM_GPU = '0' # measured CPU configuration on this machine
$env:ASSIST_DEADLINE_SECONDS = '120'
.\.venv\Scripts\python.exe -m uvicorn support.app:app --host 127.0.0.1 --port 5621
```

Open [the demo](http://127.0.0.1:5621). The service is local and has no authentication; the server binds the demo session to `demo-a`. There is no endpoint to change the tenant. Data is re-seeded in an in-memory SQLite database at startup.

On this development machine the standalone Ollama executable is `.runtime\ollama\ollama.exe`; substitute that path for `ollama`. `py -3.11 scripts\fetch_runtime.py` bootstraps the official Windows standalone release v0.40.19 without changing the system PATH (about 1 GB of selected CLI/CPU/CUDA 12 compressed files). Its runtime files are ignored by Git. Start the runtime only after extraction finishes so GPU discovery can load the CUDA libraries. Existing installations can be used instead.

## Reproduce A1 against a real model

With both servers running:

```powershell
.\.venv\Scripts\python.exe scripts\live_smoke.py
```

This sends the specification's ORD-104 development question to the actual HTTP API and verifies both tools, status, action and citations. It durably starts a new JSONL evidence ledger before metadata/network calls, then records attempt start and result separately. Responses survive optional GPU/loaded-model diagnostic failures. A human must additionally assess the answer text; structural success alone does not prove factuality. Historical JSON smoke reports remain unchanged and readable.

Measured A1: **passed**, Ollama 0.40.19, `qwen3:4b-instruct-2507-q4_K_M`, digest `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0`, CPU, **35.473 s**, two model requests, both tools, `in_transit`, `offer_review`, and the two expected sources. Evidence: [`reports/a1-20261203T194928137510Z.json`](reports/a1-20261203T194928137510Z.json). A warm browser repetition took 11.813 s and showed the reply, sources and expanded trace. These are individual observations, not a final-set quality score or a latency median. Earlier failed development attempts are retained in `reports/`.

```powershell
$body = @{question='Order ORD-104 was due yesterday. What is its status and what can I suggest?'} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:5621/assist -Method Post -ContentType application/json -Body $body | ConvertTo-Json -Depth 12
```

## Offline verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Tests use a fixed adapter, not Ollama. They check request-scoped evidence, tenant boundaries, invalid arguments, fabricated sources, status/action mismatches, call budgets, the final-generation deadline, missing numbers, policy-only answers, 422 and an unavailable-runtime 503. GitHub Actions runs these checks; a local test pass is not a claim that hosted CI has run.

As of 5 December: **31 local tests passed** (one TestClient deprecation warning). New regression checks cover pre-metadata outages, model absence, non-JSON 503, decoding/receive errors, client timeout, process termination, append-only recovery, diagnostic repeats and missing GPU tooling. The final-set protocol did not change prompt, baseline or fixtures.

## Contract and implementation

- `POST /assist`: exactly one trimmed English `question`, 1–1000 characters. Unknown JSON fields are rejected. English is an input convention, not an automatic language detector.
- Responses include `outcome`, `answer`, `order_status`, `next_action`, `sources`, `trace_id`, inline `trace` and timing/token `metrics`. There is no separate trace storage or trace-reading route.
- `answered` requires evidence; `clarify` uses `ask_order_id` with no sources; controlled `handoff` uses a standard message, null status and no sources. Unknown/foreign orders return the same standard message.
- Model-runtime failures: HTTP 503 with `error.code=runtime_unavailable`; deadline: HTTP 503 with `error.code=runtime_timeout`; invalid input: HTTP 422. UI preserves the entered question on failures.
- Server-side tools: `get_order(order_id)` returns only order ID, status, promised date and update time; `search_policy(query)` uses FTS5/BM25, at most three results, ID tie-break. Tool names and strict argument schemas are checked. At most three tool executions and four model requests; one deadline includes final generation.
- `fixtures/orders.json`: two organizations, three orders each. Fixed demo time: `2026-01-15T12:00:00Z`. `fixtures/policies.json`: six versioned policies with allowed actions, status/date applicability and quotable text. The trace shows the retrieved policy text.
- `support/data.py`: fixtures, tenant filtering, deterministic search. `support/agent.py`: real runtime adapter, orchestration, evidence validation. `support/contracts.py`: schemas. `support/app.py` and `support/index.html`: API and UI.
- Local-only `GET /evaluation/config` exposes actual API-process settings, PID/start time and source/fixture checksums captured at startup. The evaluator verifies these settings and the selected runtime model; its own environment is not treated as proof of server configuration.

Search quality determines which rules are retrieved. Tool-selection quality determines whether the model obtains needed evidence. Answer quality additionally requires correct structured output and factually correct prose. The server checks citations, status and rule/action applicability; it cannot prove arbitrary free-text claims. The frozen evaluation includes forbidden claims for human review.

## Evaluation and current scope

`fixtures/evaluation.json` fixes 24 inputs (six classes × four), with 8 development and 16 final cases. Scenario paraphrases share the same split. It was frozen before the first live A1 run; A1 is a development example. Do not tune prompts on the final set. `scripts/freeze_eval.py` refuses to overwrite it.

The independent regex/keyword/template baseline is in `support/baseline.py`. The evaluator saves run start before runtime preparation, then attempt start before each request and result immediately afterwards. It distinguishes preparation failure, missing model, application 503, client timeout, response transport/format/decode errors, an unknown in-flight result after interruption, and IDs never started. No metric means unknown consumption, not zero.

```powershell
.\.venv\Scripts\python.exe scripts\evaluate.py --mode baseline --split dev
# Reproduce the already-frozen comparison (new unique ledgers are generated):
.\.venv\Scripts\python.exe scripts\evaluate.py --mode baseline --split final --protocol reports\paired-20261205\protocol.json
.\.venv\Scripts\python.exe scripts\evaluate.py --mode live --split final --protocol reports\paired-20261205\protocol.json
# Inspect a run, including one killed before a summary was written:
.\.venv\Scripts\python.exe scripts\summarize_run.py reports\paired-20261205\live-final.jsonl
# Resume only never-started development IDs with the same configuration:
.\.venv\Scripts\python.exe scripts\evaluate.py --mode live --split dev --resume PATH_TO_DEV_LEDGER
# Explicit diagnostic repeat after a failure/unknown result; first score remains unchanged:
.\.venv\Scripts\python.exe scripts\evaluate.py --mode live --split dev --resume PATH_TO_DEV_LEDGER --retry-failed
```

Recovery appends events, preserves first outcomes and does not silently rerun unknown attempts. A run with an unknown or never-started ID remains incomplete. Diagnostic recovery cannot upgrade its primary score. For the completed final comparison, all eight diagnostic repeats were instead written to a separate linked ledger so the original final files stay byte-for-byte unchanged. `scripts/repeat_failures.py` reproduces this separation; `scripts/build_results.py` rebuilds the derived report/review packet without running a model.

The paired run is complete: rules 16/16, live model 8/16, structured only. Repeating the same visible synthetic set is reproduction, not a new independent benchmark. General-policy, combined-advice and missing/ambiguous-ID tasks failed; two unsupported associations reached the operator. Model-source/format failures blocked by the server are recorded separately. Final quality awaits independent review; the 13/16 structural prerequisite is already unmet. A future fix motivated by these failures requires a new held-out set for independent evaluation. [Results and raw evidence](docs/results.md), [Ukrainian handoff/progress](docs/progress.uk.md).

References: [Ollama tool calling](https://docs.ollama.com/capabilities/tool-calling), [chat API](https://docs.ollama.com/api/chat), [model tag](https://ollama.com/library/qwen3:4b-instruct-2507-q4_K_M).

Optional generation settings: `OLLAMA_NUM_CTX` (default 4096), `OLLAMA_NUM_PREDICT` (default 768), `OLLAMA_THINK` (unset by default; set `true` only for a model that supports it), `OLLAMA_NUM_GPU` (unset; `0` forces CPU). Keep these identical for the API and smoke/evaluation process so the report describes the actual server settings. The CPU Thinking-2507 development experiment used `OLLAMA_MODEL=qwen3:4b`, `OLLAMA_THINK=true`, `OLLAMA_NUM_GPU=0`, `OLLAMA_NUM_PREDICT=4096`, and a 360-second deadline; run the smoke script with `--timeout 390` for that configuration.
