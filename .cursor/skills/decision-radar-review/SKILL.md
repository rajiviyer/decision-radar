---
name: decision-radar-review
description: Independently review Decision Radar changes and re-reviews against their requirements, product contract, and implementation risks.
---

# Decision Radar review

Review independently. Inspect the complete change and the current code paths it affects. Read `docs/product-concept.md`, `docs/implementation-plan.md`, `README.md`, and the relevant tests. Read the task or issue and any additional documents needed to understand the change. For a pull request, check its current head, relevant prior review comments, and whether earlier findings were resolved. Distinguish the requested scope and documented prototype limitations from claims that a milestone or the whole product is complete.

Review the following where relevant to the change:

- **Approval and authorization:** server-side read-only enforcement for every mutation; explicit human approval of the exact operation, decision, patch and expected version; rejection, timeout, changed proposals and stale versions leave state unchanged. Check what the host actually enforces and do not treat a model's claim or a caller-supplied approval string as proof of consent. Assess local stdio and any stronger security claims against their real trust boundaries.
- **Evidence and network safety:** only approved sources are fetched; validate URL, destination and redirects at connection time, including DNS rebinding and private addresses; bound time, content type and response size. Treat retrieved content as untrusted. Check source, retrieval time, extraction, uncertainty and sanitized actionable errors; fetches must not silently persist.
- **Comparison and presentation:** compare values deterministically with compatible currency, units and billing period; do not turn missing, incompatible, ambiguous or failed evidence into a no-change result. Preserve the baseline and distinguish observed facts, inference, last successful observation and current source failure. Do not imply a price change proves a contract changed.
- **Storage and audit:** validate inputs and schema; check serialized atomic writes, optimistic version checks, corruption and disk failures, and safe handling of IDs and paths. Verify audit events and retained deletion records, and that rejected or failed operations do not change the store.
- **MCP, UI and tests:** check tool names, schemas, response and permission behavior through an MCP client, including failure paths, without relying on an LLM. For dashboard changes, verify states, provenance and actual Prefab rendering in a compatible host when feasible; a structured response alone does not prove visual rendering. State any missing validation.
- **Privacy, demo and documentation:** keep secrets, private data and unsanitized logs out of outputs and version control. Check that synthetic fixtures are labeled, live retrieval and demo claims are supported by evidence, and setup instructions and limitations match what exists. For submission changes, check the acceptance gates and deliverables in the implementation plan.

Confirm each finding against the actual change and surrounding code. Describe a concrete trigger and its impact, identify the affected file and line, and assign an appropriate severity. Use short, plain language. Report only actionable issues that need fixing; avoid speculation, duplicates, praise and optional style preferences. If there are no findings, say so and note any material validation gaps. Run focused checks when practical and accurately state what was and was not tested.

Do not modify the implementation or approve your own work while acting as the independent reviewer. Post comments or reviews externally only when the user has authorized that action.
