# Grounded Support Assistant

A local support-operator demo: Ollama selects read-only tools, then the server checks the requested order, structured facts and citations. All data is synthetic; the operator reviews the reply.

[Paired results](docs/results-v2.md): rules **11/16**, live pipeline **15/16**, automatic structured checks only. Independent human factuality assessment remains pending. [Browser demonstration](docs/demo-v2.md) · [A/B worksheet](docs/factuality-review-v2.html).

## Offline verification from the project root (PowerShell)

Requires Python 3.11 and network access for the locked Python dependencies. Ollama and the API are not required. Run this complete block from the checkout root. Each run creates a new external output directory; repeating the block keeps earlier ledgers intact.

```powershell
py -3.11 -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Virtual environment failed' }
$Python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
& $Python -m pip install -r requirements.lock.txt
if ($LASTEXITCODE -ne 0) { throw 'Locked installation failed' }
& $Python -m pip install --no-deps -e .
if ($LASTEXITCODE -ne 0) { throw 'Project installation failed' }
& $Python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
$Runs = Join-Path $env:TEMP ('grounded-support-runs-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $Runs | Out-Null
$BaselineReport = Join-Path $Runs 'baseline-final.jsonl'
& $Python scripts/evaluate.py --mode baseline --split final --dataset fixtures/evaluation-v2.json --protocol reports/paired-v2-20261205/protocol.json --report "$BaselineReport"
if ($LASTEXITCODE -ne 0) { throw 'Baseline failed' }
& $Python scripts/summarize_run.py "$BaselineReport"
if ($LASTEXITCODE -ne 0) { throw 'Summary failed' }
& $Python scripts/verify_v2_results.py --check
if ($LASTEXITCODE -ne 0) { throw 'Retained v2 verification failed' }
if (Test-Path 'PUBLIC-EXPORT.json') {
    & $Python scripts/verify_public_export.py
    if ($LASTEXITCODE -ne 0) { throw 'Public inventory failed' }
}
Write-Output "New baseline evidence: $BaselineReport"
```

`--check` validates the **retained** paired results and blank independent-review packet, without rewriting their integrity report. It does not grade the newly generated baseline ledger: that ledger has its own summary. The public verifier checks the exact exported file set and hashes. New reports must stay outside the export, including their automatically created `.summary.json` files. Only the named Python/Git local tool directories are exempt from its inventory.

## Live demonstration (additional prerequisites)

Install Ollama and pull `qwen3:4b-instruct-2507-q4_K_M` (about 2.5 GB). Start `ollama serve` if necessary. In a separate PowerShell console at the project root, start the API:

```powershell
$env:OLLAMA_URL = 'http://127.0.0.1:11434'
$env:OLLAMA_MODEL = 'qwen3:4b-instruct-2507-q4_K_M'
$env:OLLAMA_NUM_GPU = '0'
$env:OLLAMA_NUM_CTX = '4096'
$env:OLLAMA_NUM_PREDICT = '768'
$env:ASSIST_DEADLINE_SECONDS = '120'
.\.venv\Scripts\python.exe -m uvicorn support.app:app --host 127.0.0.1 --port 5623
```

Open [the local form](http://127.0.0.1:5623). It has no authentication, binds the synthetic session to demo-a and uses fixed time 2026-01-15T12:00:00Z. The recorded model used temperature 0 and seed 42. A different configuration requires a separately labelled protocol.

With both Ollama and the API available, run these commands in another project-root PowerShell console. Live repetition is reproduction on an already visible set, not a fresh benchmark.

```powershell
$Python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
$Runs = Join-Path $env:TEMP ('grounded-support-live-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $Runs | Out-Null
$SmokeReport = Join-Path $Runs 'a1-smoke.jsonl'
$LiveReport = Join-Path $Runs 'live-final.jsonl'
& $Python scripts/live_smoke.py --url http://127.0.0.1:5623 --report "$SmokeReport"
& $Python scripts/evaluate.py --mode live --split final --url http://127.0.0.1:5623 --dataset fixtures/evaluation-v2.json --protocol reports/paired-v2-20261205/protocol.json --report "$LiveReport"
& $Python scripts/summarize_run.py "$LiveReport"
```

These CLI tools preserve preparation failures and interrupted attempts. A partial ledger is not a completed score. Model/tool/source identity must match the protocol; starting an API does not by itself establish a matching configuration.

## Recovery and diagnostic repetition (conditional examples)

Only use resume on an existing **external development** ledger with unchanged configuration. Select its actual path when prompted; resume appends to that ledger and does not replace first attempts. `--retry-failed` is an explicit diagnostic operation. These examples need the API and Ollama running.

```powershell
$Python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
$DevLedger = Read-Host 'Absolute path of an existing external development JSONL ledger'
& $Python scripts/summarize_run.py "$DevLedger"
& $Python scripts/evaluate.py --mode live --split dev --url http://127.0.0.1:5623 --resume "$DevLedger"
& $Python scripts/evaluate.py --mode live --split dev --url http://127.0.0.1:5623 --resume "$DevLedger" --retry-failed
```

Diagnostic final repeats require an existing complete external live ledger. They go to a new external directory and never replace the retained first attempts:

```powershell
$Python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
$Primary = Read-Host 'Absolute path of the complete external live JSONL ledger'
$Runs = Join-Path $env:TEMP ('grounded-support-repeats-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $Runs | Out-Null
$RepeatReport = Join-Path $Runs 'diagnostic.jsonl'
& $Python scripts/repeat_failures.py --primary "$Primary" --protocol reports/paired-v2-20261205/protocol.json --report "$RepeatReport" --dataset fixtures/evaluation-v2.json
```

## Evidence and scope

The private source repository verifies 58/58 historical evidence files against its preservation manifest. An exported derivative has a different retained/redacted subset; its exact coverage and hashes are documented in PUBLIC-EXPORT.json. Do not treat private byte-preservation claims as claims about redacted or omitted public files.

The new set has 32 dev and 16 final synthetic questions. All visible v1 examples are now development material. The two final sets differ, so v1/v2 scores do not establish a causal improvement. The unchanged rule baseline and the model-plus-server pipeline receive the same corpus and requests within each paired run. Server guards contribute to live results.

At most four model requests and three tool executions share a 120-second deadline. A complete order ID must come from the current question; foreign/absent orders have the same external handoff. Source arrays use this request's evidence and applicable status/date rules. Free-text correctness still requires human assessment. Runtime failures return 503; invalid input returns 422. Tests cover these contracts, access boundaries, budgets, failure accounting and review/export integrity.
The private originals verify 58/58 historical files. In this derivative, 43 are byte-identical, 3 are redacted/changed, and 12 are omitted by the public composition policy. PUBLIC-EXPORT.json lists the paths and exported hashes; it does not establish private byte-preservation for altered or missing files.
