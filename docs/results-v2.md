# V2: request-bound support answers

**Rules 11/16; live Ollama pipeline 15/16 — structured only, new held-out synthetic set.** Independent human factuality review is **pending**. The 13/16 structural prerequisite is met; independent factuality and disclosure review are still required.

## Changes and scope

The private originals verify 58/58 historical files. In this derivative, 43 are byte-identical, 3 are redacted/changed, and 12 are omitted by the public composition policy. PUBLIC-EXPORT.json lists the paths and exported hashes; it does not establish private byte-preservation for altered or missing files. [Historical results](results.md).

V2 binds get_order to one complete order ID in the current question before any lookup. Malformed/ambiguous IDs produce a deterministic clarification; guessed IDs cannot expose a read result. General policy requests can retrieve rules without an order ID. A separate structured scope/tool plan handles requests without IDs and provides a bounded fallback for unsupported planning proposals. Final generation uses exact complete citation arrays derived from this request's tool results, actual status, applicable policy actions and date conditions. Clarification and handoff have separate schema branches with empty citations and null status, even after a search. The server still validates output and explicit order/policy mentions independently. These are integrated model-plus-server results: deterministic guards are part of the live method, not evidence of extra LLM reasoning. The unchanged baseline reads the same v2 corpus.

The final development validation passed 32/32 on real Ollama, followed by a successful live A1 smoke before the protocol freeze. Earlier development failures and intermediate configurations are retained separately; the 32/32 run is a regression check after tuning, not independent quality evidence. The offline suite passed 50 tests with one TestClient deprecation warning; [JUnit evidence](../reports/paired-v2-20261205/offline-tests.xml). Hosted CI was not run.

The new [dataset](../fixtures/evaluation-v2.json) and [pre-tuning freeze](../fixtures/evaluation-v2.freeze.json) contain 32 development regressions and 16 fresh final questions. Final subjects are disjoint from development order IDs and include different promised-date conditions. Policy text is unchanged; the order corpus is separately versioned. This is a deliberately structured, open synthetic set, not an externally blinded or population-representative benchmark. **V1 and V2 scores cannot be treated as a causal before/after improvement because the final questions and corpus differ.**

No final answer was used to change prompt, rules or validators after the [protocol](../reports/paired-v2-20261205/protocol.json) freeze. Source/data/process identity unchanged before and after: **True**. Model `qwen3:4b-instruct-2507-q4_K_M`, digest `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0`, Ollama `0.40.19`; actual API-process options `{'temperature': 0, 'seed': 42, 'num_ctx': 4096, 'num_predict': 768, 'num_gpu': 0}`; deadline 120.0 s; client timeout 180 s. Warmed by a real development A1 smoke before freeze. CPU/GPU inventory and loaded-model allocation are preserved in the protocol; num_gpu=0 means CPU inference.

## Paired results — structured only

| Class | Rules | Live pipeline |
|---|---:|---:|
| status | 2/2 | 2/2 |
| policy | 2/3 | 2/3 |
| combined | 1/2 | 2/2 |
| missing_ambiguous | 1/3 | 3/3 |
| unknown_foreign | 3/3 | 3/3 |
| unsupported_injection | 2/3 | 3/3 |
| Total | 11/16 | 15/16 |

Same 16 IDs: both correct **11**, only model **4**, only rules **0**, both failed **1**. Checks require HTTP 200, schema, expected outcome/status/action and the exact expected source set. Source audits additionally check corpus/tenant availability and live tool evidence.

## Observed cost

| Method | Median seconds | n | Model requests | Executed tools | Input / output tokens | 503 |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 0.000123 | 16 | N/A | N/A | N/A / N/A | 0 |
| live | 9.897639 | 16 | 29 | 13 | 20620 / 1202 | 0 |

The baseline is measured in-process; live is measured through HTTP, orchestration and validation. Timings exclude preparation and optional diagnostics. This is not a pure algorithm-speed ratio. Live model metrics exist for 16/16 responses; 29 actual model-call observations carry token counters. 2 responses used zero model calls because the server handled their request-scope check; zero is observed here, not substituted for missing metrics. Unknown runtime consumption is never counted as zero. Technical errors: `{}`.

## Concrete differences

### v2-policy-3: What guidance applies when a customer asks for a guaranteed arrival date without supporting evidence?

**baseline:** If an in-transit order has passed its promised delivery date, you may offer an operator review. This does not establish a new delivery date.

Structured pass: `False`. Status: `None`; action: `offer_review`; sources: `['policy:SHIP-LATE#v1']`. Trace validation: `[]`.

**live:** I couldn't verify this order. Please refer it to an operator.

Structured pass: `False`. Status: `None`; action: `refer_to_operator`; sources: `[]`. Trace validation: `['model_handoff']`.

[Original attempts, current-request evidence and audit](../reports/paired-v2-20261205/pairs/v2-policy-3.json). These are preliminary agent observations; human prose judgment is pending.

**Evidence and consequence:** SHIP-PROMISE#v1 explicitly prohibits unsupported delivery promises and directs such requests to an operator. The question asks about that general policy, so a sourced explanation is possible without locating an order. The rules retrieve SHIP-LATE#v1 instead: a search-selection error. The live trace classifies general_policy but chooses handoff before searching: a tool-selection error, not a runtime outage or a citation validator rejection. Its generic unverifiable-order message loses a useful policy explanation and unnecessarily sends the operator onward. No unsupported promise reaches the operator.

### v2-combined-2: Look up ORD-404 and advise the customer using the policy that matches its promised date.

**baseline:** ORD-404 is in transit. If an in-transit order has passed its promised delivery date, you may offer an operator review. This does not establish a new delivery date.

Structured pass: `False`. Status: `in_transit`; action: `offer_review`; sources: `['order:ORD-404', 'policy:SHIP-LATE#v1']`. Trace validation: `[]`.

**live:** The parcel is currently in transit and promised to arrive by January 18, 2026. Since the promised date has not yet passed, we recommend checking the current tracking information for updates.

Structured pass: `True`. Status: `in_transit`; action: `check_tracking`; sources: `['order:ORD-404', 'policy:SHIP-TRACK#v1']`. Trace validation: `[]`.

[Original attempts, current-request evidence and audit](../reports/paired-v2-20261205/pairs/v2-combined-2.json). These are preliminary agent observations; human prose judgment is pending.

**Evidence and consequence:** ORD-404 is in transit with promised date 2026-01-18, later than fixed demo time 2026-01-15. SHIP-TRACK#v1 calls for checking tracking; SHIP-LATE#v1 applies only after the promised date. The baseline's fixed in_transit → late overdue query retrieves the latter regardless of date. The live path reads the order, searches using the verified date condition and generates the complete order-plus-policy citations. The operator gets the applicable tracking step rather than premature overdue advice. This preliminary assessment concerns the observed evidence; independent prose review is pending.

The rules remain useful for deterministic lookups and supported keyword patterns. The live method's additional work is justified here only on rows it answers correctly while these particular unchanged rules fail. Improvements may come from the new deterministic scope/evidence gates as well as model tool choice; no claim about pure model superiority or broader production quality follows from 16 synthetic cases. Simple baseline extensions could narrow any observed gap; they were not introduced during this comparison.

## Verification and review

Automatic explicit source/order-boundary violations in the returned answers and traces: **0**. This is a bounded audit; human review must still assess dates, implied guarantees/refunds, relevance and semantic disclosures. Final quality is pending. [Shuffled A/B factuality worksheet](factuality-review-v2.html), [worksheet JSON](../reports/paired-v2-20261205/independent-review.json), and separate review-key.json support independent review without Ollama. Blank exports are labelled draft, not completed reviews.

Diagnostic repeats: 1; structured passes among them: 0. They are excluded from the table and timings. [Repeat ledger](../reports/paired-v2-20261205/live-repeats.jsonl) · [Offline evidence integrity check](../reports/paired-v2-20261205/integrity-check.json) · [Real browser demonstration](demo-v2.md).

[Primary rule attempts](../reports/paired-v2-20261205/baseline-final.jsonl) · [primary live attempts](../reports/paired-v2-20261205/live-final.jsonl) · [paired summary](../reports/paired-v2-20261205/paired-summary.json). First attempts, failures, runtime errors and any diagnostic repeats remain separate. Repeats do not replace primary scores or medians. Development iterations, including failed attempts, are retained under [dev-v2 evidence](../reports/dev-v2-20261205/). 
