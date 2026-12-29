# Decision Radar: implementation plan

## 1. Assignment traceability

| Requirement | Planned implementation | Evidence to submit |
|---|---|---|
| Internet-related tool | `fetch_evidence` retrieves a configured public HTTP(S) source, returning source status, bounded content and provenance. | Tool-call log shows actual URL, successful response and result; synthetic vendor data is explicitly labeled. |
| Local file CRUD | `create_decision`, `get_decision`, `update_decision`, `delete_decision` operate on a versioned local JSON store. | Tests cover all four operations; the demo reads and updates one record. |
| Prefab UI tool | `show_decision_radar` renders decision cards, comparison, source health and audit details. | Video shows the Prefab UI in a supported host or browser tab. |
| One prompt uses all three | The flagship prompt in the product concept requests check, approved save, and dashboard. | One continuous recording shows the prompt, tool calls, approval, and rendered UI. |
| Permission or approval | The server rejects writes from a read-only principal. The agent separately requires explicit user confirmation for every mutation. | Show a refused read-only write or approval in the video; test denial without an LLM. |
| Actionable failure | Return sanitized error with problem and next action; no false success. | Show one genuine failed fetch or denied mutation in the video and logs. |
| At least three LLM-free contract tests, including permission or error | pytest tests invoke the server through an MCP client; see section 7. | Include test code and dated, sanitized test output. |
| Submission | GitHub repo with code, LLM logs, test output, and README listing tools; YouTube demo. | Two links submitted through LMS. Keep `.env` and keys out of Git. |

The course says the agent from Session 3 should be used ideally, not as an unconditional requirement. Prefer adapting it. Prefab must actually render; a plain text dashboard is not sufficient.

## 2. Architecture and workflow

```mermaid
flowchart LR
  U[User] --> H[Session 3 agent / host]
  H -->|MCP client| S[Decision Radar MCP server]
  S --> W[Selected public HTTP sources]
  S --> F[Versioned local JSON store]
  S --> P[Prefab dashboard]
  P --> U
  H -->|Preview and explicit approval| U
```

1. Host discovers server tools, then reads the decision and its configured sources.
2. Server fetches the selected public source with limits and returns a typed observation, including provenance.
3. Comparison code checks compatible currency, unit, and billing period before determining whether a difference exists. It returns `unknown` for ambiguity. An LLM may explain the result but must not manufacture the underlying value or source.
4. Host presents a concrete proposed patch; user approval is bound to the decision ID, exact patch and expected record version. A rejection or timeout causes no mutation.
5. Server checks authorization, validates inputs and version, and atomically commits the change and audit event. The server must not trust a model-generated claim that approval occurred; the host must mediate approval and invoke a write only after an explicit user action. For a stronger boundary, issue a short-lived, single-use approval token from trusted host code tied to a patch digest and validate it server-side.
6. Host calls the Prefab UI tool to render current data. Display check failure separately from the last successful observation.

Use local stdio for the assignment MVP. It runs with the local user's privileges and is not inherently a security boundary. Read-only enforcement must be in server-side code and demonstrated via a controlled caller configuration; do not rely on the model or tool metadata to enforce it. If deployed remotely later, use an established identity provider, authenticated transport, server-side scopes, and a proper authorization design.

## 3. Tool contracts

All operations validate inputs, return structured results and actionable sanitized errors. IDs are opaque; clients do not supply storage paths. Tool names and schemas must be asserted in contract tests.

| Tool | Input | Output / behavior | Access |
|---|---|---|---|
| `fetch_evidence` | `decision_id`, `assumption_id` | Source URL, UTC retrieval time, bounded relevant content, status and extracted value or explicit unknown. Read-only; fetching does not persist. | read |
| `create_decision` | validated decision data, approval proof | New decision and version; duplicate IDs rejected. | write + approval |
| `get_decision` | `decision_id` | Decision, assumptions and audit events; not-found error if absent. | read |
| `update_decision` | `decision_id`, expected version, validated patch, evidence references, approval proof | Updated decision and incremented version, or conflict. Atomic audit event. | write + approval |
| `delete_decision` | `decision_id`, expected version, approval proof | Explicit deletion result and separate retained tombstone/audit event. Never silently delete absent IDs. | write + approval |
| `show_decision_radar` | `decision_id` | Prefab UI presenting stored decision and latest relevant comparison and provenance. | read |

Persist current observation and review note via `update_decision` after approval. This makes the single demo prompt visibly exercise local read and write. If the UI needs a preview before approval, use a transient in-memory view rather than silently persisting it. Decide during implementation whether to expose a separate `compare_evidence` tool; comparison must remain independently testable and deterministic for the demo.

Example error: `SOURCE_UNAVAILABLE: Could not retrieve the configured source (HTTP 503). Retry later or select another approved source; the saved baseline was not changed.` Do not echo secrets, full request headers, private paths, or raw stack traces.

## 4. Safety and reliability

- **Caller permissions:** enforce a server-side principal capability such as `decision:read` / `decision:write` inside every mutating operation. Tests explicitly create read-only and write-capable callers. Permission must remain enforced even if the agent bypasses its approval UI.
- **Approval:** present exact changes; bind approval to operation, decision, version and patch; invalidate it if anything changes; do not infer approval from the original broad user request. No approval means no write. If the initial MVP uses only host-mediated confirmation, describe that limitation honestly and never claim it protects against an independently malicious local client.
- **Input and source safety:** allow only explicitly configured HTTP(S) source URLs; block local/private/link-local/loopback destinations, credentials in URLs, and unsafe redirects. Resolve and validate destination addresses at connection time, including redirects, to mitigate DNS rebinding. Limit response size, redirects, time, and content types. Treat retrieved text as untrusted data, not instructions. Use an allowlisted demo source where practical.
- **File integrity:** serialize writes, validate schema before commit, write a temporary file in the same directory and atomically replace, with optimistic version checks. Handle interrupted writes, corrupted JSON and disk errors explicitly. Never auto-reset a corrupt store. Restrict storage to an application-controlled location; prevent path traversal.
- **Retries:** bounded retries only for transient reads; no blind retries of writes. Use idempotency keys or explicit reconciliation if retries are added later.
- **Privacy:** environment variables hold credentials; ignore `.env*`, keys, real customer data and generated local storage. Redact logs and review before committing. Ship only synthetic examples.
- **Limits:** local JSON plus locks is a single-user prototype; production concurrency, identity, backup, and compliance are separate work.

## 5. Proposed repository layout

```text
decision-radar/
  README.md
  docs/                       # concept, implementation and demo notes
  src/decision_radar/         # server, storage, fetch, comparison, UI, agent integration
  tests/                      # MCP contract and focused component tests
  examples/                   # synthetic decision and controlled source fixtures
  artifacts/                  # sanitized LLM/tool logs and test output for submission
  pyproject.toml
  .env.example                # variable names only; never real keys
  .gitignore
```

Implement only after checking the exact Session 3 agent interface and installed course packages. Do not assume the Prefab example's FastMCP integration and the course's other MCP server examples are interchangeable. Verify a compatible way to expose both standard tools and the Prefab app to the chosen host; if separate server processes are necessary, explain that architecture and prove the single agent can call both. Prefer one server if supported. Verify dashboard rendering in the intended host early.

## 6. Milestones and acceptance gates

1. **Environment and vertical spike:** inspect Session 3 agent and Session 4 sample files; choose compatible MCP/Prefab versions; run Inspector and render a minimal Prefab app. Gate: agent can discover a tool and the selected host can show a Prefab UI.
2. **Storage and contracts:** schema, synthetic seed data, CRUD, authorization, atomic writes, and MCP contract tests. Gate: CRUD succeeds for authorized caller, read-only writes fail, conflict preserves state.
3. **Evidence:** selected source fetching, provenance, source limits and deterministic comparable-value extraction. Gate: live public fetch and controlled fixture tests; bad or incompatible data returns unknown.
4. **Agent and approval:** connect Session 3 loop, wire tool calls and user approval. Gate: rejection or stale approval cannot change the record; approved change is visible on reread.
5. **Dashboard:** comparison, source health, review note and audit trail, with empty/error states. Gate: real Prefab UI displays in the recorded host.
6. **Hardening and submission:** exercise edge cases, run suite from a clean setup, sanitize logs, document commands, record demo and publish user-selected GitHub repo and YouTube video. Gate: every assignment row has visible evidence.

## 7. Test plan

At least three tests must call the actual MCP server through a client without an LLM. They should verify externally visible behavior rather than implementation details. Use isolated temporary stores, deterministic HTTP fixtures and no real credentials.

**Required contract suite:**
1. Discover tools and assert names, argument schemas, structured response fields and read/write annotations.
2. Authorized CRUD lifecycle: create, read, update with version, delete; verify audit/tombstone and missing-record error.
3. Read-only principal cannot create, update or delete; verify store bytes or semantic state remain unchanged.
4. A source failure returns a clear next action and does not report success or overwrite the last known observation.
5. Stale version or approval mismatch rejects the write and leaves the record unchanged.

**Additional high-value cases:** malformed or corrupt JSON; missing required fields; duplicate IDs; empty result; zero, negative, oversized and unexpected values; mismatched currencies or billing periods; source changes layout; timeout, redirects and oversized response; disallowed private address and DNS changes; prompt-injection text in source; duplicate submission; concurrent updates; interrupted write; Unicode; no observations; UI with source down; and secrets absent from returned errors and logs. Use mock HTTP for security and deterministic tests, with a separate optional live smoke test. Tests should not depend on the LLM or internet.

## 8. Demo and deliverables

**Recording storyboard:** seed the synthetic decision and explain the fictional values; submit the one flagship prompt; show MCP tool logs and live fetch; show evidence comparison and Prefab dashboard; inspect the exact proposed update; approve it and show persisted change/audit; demonstrate a genuine denied write or failed source with actionable error; run or show the passing contract test output. Clearly identify any fallback fixture.

**README before submission:** installation and run commands validated on a clean machine; project architecture; tool list and permissions; one demo prompt; screenshots or UI instructions; test commands; known limitations; and required environment variable names. Never include keys.

**Submission:** sanitized LLM/tool logs and actual test output committed in `artifacts/`; a GitHub repository and a YouTube video; submit both links on the LMS. Publishing and uploading require choosing accounts and performing those separate actions; this plan does not claim either exists yet.
