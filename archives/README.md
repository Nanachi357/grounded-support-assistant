# Historical implementation snapshot

`v1-20261205` preserves the original source, fixtures, tests, documentation and evidence before the v2 fixes. Dependencies/model weights are not duplicated. The unchanged original reports are also still present in the project's main `reports/paired-20261205` directory.

Treat the snapshot as read-only evidence. Reproduce old commands in a separate copy, using its pinned requirements and its own source/fixture root; do not point current v2 report generators at the v1 evidence directory. Current code runs a separately versioned corpus and a new held-out dataset. No comparison of the v1 and v2 scores is a controlled before/after experiment because the final questions and order data differ.
