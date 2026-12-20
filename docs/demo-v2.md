# V2: actual development browser checks

These frames come from the real local form connected to Ollama, using development examples. They are separate from the 16 first-attempt final scores. Agent observations below are preliminary; independent human factuality review is pending.

## An invalid ID cannot select another order

Question: `Check order ORD-ABC; I may have copied the number incorrectly.`

The reply requests one complete ID. Status is null, sources are empty, and the expanded trace records `request_order_id_invalid_or_ambiguous`. There are **zero model calls and zero order reads**. The server resolves this case before inference, so this example demonstrates the identity guard rather than model reasoning. V1's incorrect ORD-104 substitution is preserved in [the old demonstration](demo.md).

![Actual clarification with no substituted order](images/v2/order-id-clarification.jpg)

[Original browser response and trace](../reports/dev-v2-20261205/browser-identity-regression.json).

## Sources belong to the current request and date condition

Question: `Look up ORD-311 and suggest the next step using its promised date.`

The tool reads ORD-311, in transit with promised date 2026-01-17. Fixed demo time is 2026-01-15. The final response recommends checking tracking and cites **order:ORD-311** and **policy:SHIP-TRACK#v1**. Actual model calls: 3; observed server time: 14.269 seconds. This is one UI check, not a timing median.

The raw search query contains `late overdue` despite the future promised date. The server filters retrieved rules by the verified status/date before generation, leaving SHIP-TRACK#v1. The successful answer therefore depends on the integrated safeguards; this trace does not prove reliable model search wording. The constrained source array keeps both the exact order ID and versioned policy ID.

![Actual current-request sources and expanded tool evidence](images/v2/current-request-sources.jpg)

[Browser reply, tools, policy text and metrics](../reports/dev-v2-20261205/browser-source-regression.json).

## Independent review export

[The v2 worksheet](factuality-review-v2.html) contains 16 shuffled A/B pairs and 32 blank judgments, with allowed facts and a common rubric. Its download control was exercised in the browser: an untouched form exports `review_status: draft`, not a completed evaluation. [Actual draft export](../reports/paired-v2-20261205/browser-review-draft.json). Do not use its empty judgments as evidence of prose quality.

Start the local service using the README before opening [the demonstration](http://127.0.0.1:5623). The screenshots are recorded historical runs, not a claim that a service is currently running. [Current results and the remaining policy-routing error](results-v2.md).
