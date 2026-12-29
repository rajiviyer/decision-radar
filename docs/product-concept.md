# Decision Radar: product concept

## One-sentence pitch

A decision journal that watches selected evidence and tells you when an assumption deserves another look, with a clear audit trail and a human in control of changes.

## Problem and user

A technology or operations lead makes a choice based on facts such as pricing, support dates, or contractual limits. Months later the facts may change, but the decision record remains unchanged. Their current workflow—remembering to revisit notes, checking sources, and briefing colleagues—is fragmented.

The first user is an individual technology lead reviewing a vendor choice. The first job is: “Tell me which assumptions behind this decision may need review, show me why, and help me update the record.”

## Product promise

Decision Radar maintains a baseline, checks a small set of explicitly selected sources, and shows possible changes with evidence. It is a review assistant, not an authoritative source of truth or a substitute for the decision maker. It must distinguish observed facts, inferred implications, unknowns, and approved changes.

## Flagship scenario

A fictional team selected a service called Orbit Cloud. Its recorded assumption is: “The standard plan costs $25 per user per month, according to the vendor pricing page.” The saved baseline points to a controlled, publicly accessible demo source. A current test fixture reports $32. These are synthetic values for the demo, not claims about a real vendor.

1. User: “Review our Orbit Cloud vendor decision. Check the pricing source against the recorded assumption, prepare and save a review update with my approval, and show the Decision Radar dashboard.”
2. Agent reads the decision and retrieves the configured source. It records URL, retrieval time, extracted relevant text, and source status. The comparison highlights $25 versus $32; deterministic numeric comparison handles this demo.
3. Dashboard displays **Needs review**, baseline and observed values, source link, last checked time, and a proposed review note. This is an observed price difference, not proof that a negotiated contract changed.
4. The agent presents the exact proposed record change. The user approves it. The server checks write permission and the expected record version before applying it.
5. The dashboard refreshes to show the approved review note and the audit event. The decision itself remains active until the user explicitly changes its status.

The live demo should use a real, user-controlled or accessible HTTP endpoint serving the synthetic source. A local fixture or snapshot is useful for reproducible tests and as a clearly labeled backup, but should not be represented as a successful live internet fetch. If a public source becomes unavailable, show a truthful failure and switch to the labeled fallback rather than inventing results.

## Experience

- **Radar overview:** decision title, owner, review date, status, count of assumptions needing review, last successful check, and source health.
- **Evidence comparison:** baseline versus current observation, matching units, source link and timestamp, plus an explicit uncertainty or extraction warning.
- **Action panel:** proposed review note, before/after preview, approval or rejection, and record version.
- **Audit trail:** timestamp, actor, action, decision ID, and the approved change. Avoid showing credentials or unnecessary source text.

Statuses: `unreviewed` (no valid comparison), `no_change_detected` (checked and comparable), `needs_review` (difference or ambiguity warrants review), and `source_unavailable` (no reliable current observation). A failed check must never be displayed as “no change.” Do not claim a risk score has predictive validity.

## Data model

- Decision: stable ID, title, context, owner, status, created/updated timestamps, integer version, assumptions, and audit events.
- Assumption: ID, statement, baseline value, unit/currency and period if applicable, baseline source URL, baseline date, comparison method, and latest observation reference.
- Observation: ID, assumption ID, source URL, fetched-at UTC time, HTTP/source status, relevant text or structured value, extraction method, value/unit, and uncertainty. Preserve a bounded excerpt and provenance; do not silently overwrite the baseline.
- Proposal: ID, decision ID, expected version, explicit patch, evidence references, created-at time, and status. Treat it as untrusted until validated and approved.
- Audit event: action, actor, UTC timestamp, proposal ID and changed fields; keep append-only within the local store.

Use a versioned JSON file with an explicit schema and separate example data. Local storage is single-user for the MVP; it is not a multi-tenant database.

## Scope

MVP: one vendor-pricing scenario; one or a few user-selected sources; structured comparison for a currency/period pair; create/read/update/delete local decisions; approval-gated mutations; traceable observations; Prefab dashboard; and the assignment demonstration.

Later: multiple source types and decisions, scheduled monitoring, richer extraction, collaborative ownership, notifications, authenticated services, and additional MCP clients. Do not imply these are already implemented.

## Success criteria

- One prompt completes the end-to-end journey with visible internet retrieval, local read and approved write, and Prefab UI.
- A reviewer can trace every displayed observation to a source and timestamp and distinguish it from an inference.
- A read-only caller cannot mutate records; a denied or rejected proposal leaves the file unchanged.
- Source failure, incompatible units, stale writes and malformed inputs produce actionable errors and never silently become “no change.”
- The video, repository, logs, and passing LLM-free tests satisfy the assignment checklist in the implementation plan.
