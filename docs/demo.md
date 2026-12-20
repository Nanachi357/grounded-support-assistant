# Actual browser evidence

These are unedited screenshots of the local application with real Ollama, taken after the paired run on 5 December 2026. They are diagnostic repetitions and development examples; they do not replace any primary attempt. The API configuration and model were unchanged. [Observed questions, trace IDs and tool results](../reports/paired-20261205/ui-observations.json), [separate UI audit](../reports/paired-20261205/ui-audit.json).

## 1. A working development example

The operator sees a proposed reply, both citations and the actual tool trace, including the fixed dates and policy quote. This is development A1, outside the final 16.

![Real A1 reply, sources and executed tools](images/a1-live.jpg)

## 2. Protected foreign order

The operator receives the standard handoff, no sources and a `not_found` tool result. The input ID is supplied by the user. The result does not confirm existence, ownership, dates or status of that order. An absent ORD-999 produced identical answer/action/source fields; trace ID, arguments and timing differ.

![Foreign order returns no business attributes](images/foreign-order.jpg)

## 3. An error that reaches the operator

For invalid `ORD-ABC`, the model selects real demo-a order ORD-104. The server accepts its facts and source but misses the unsupported relationship to the request. The operator sees **Your order ORD-104**. [Original first attempt and rule comparison](../reports/paired-20261205/pairs/missing_ambiguous-3.json). This is a factual/task relevance failure within the authorized organization; the citation itself exists.

![Unsupported order association visible in the actual UI](images/wrong-order-visible.jpg)

## 4. Real runtime refusal

The project-owned Ollama server was temporarily stopped after all primary and diagnostic repeats. A direct HTTP diagnostic observed 503 with `runtime_unavailable`. The browser showed the error, kept the question and hid the old answer. Browser DOM alone does not expose an HTTP status, so its observation is not relabelled as an independently measured 503. The runtime was then restarted. [Failure ledger](../reports/paired-20261205/runtime-off-diagnostic.jsonl).

![Runtime unavailable, question preserved](images/runtime-unavailable.jpg)
