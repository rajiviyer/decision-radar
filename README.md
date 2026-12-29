# Decision Radar

Decision Radar is a local prototype for reviewing assumptions against selected evidence. The example vendor and prices are fictional. The server exposes MCP tools, stores a versioned JSON journal and supplies a Prefab dashboard. This is **not yet the complete assignment demo**: the Session 3 agent has not been integrated and no public demo source has been configured or verified. No recording, LLM logs, or video is supplied.

## Setup

Python 3.11 or later. From the repository root:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
python -m pytest -q
```

The server uses FastMCP 3.1.1 and Prefab 0.15.0. For an MCP host supporting MCP Apps, configure its stdio server command as `python -m decision_radar.server`. By default it is read-only. Set `RADAR_STORE` to the local file path if needed, `RADAR_WRITABLE=1` to enable writes, and `RADAR_ALLOWED_URLS` to a newline-separated list of exact approved HTTPS URLs. Environment variables belong in the host's server configuration. The CLI uses the same store and allowlist.

```powershell
python -m decision_radar.cli seed
python -m decision_radar.cli review
```

## Docker (stdio MCP server)

With Docker Desktop or another working Linux Docker engine, build the image and seed a named volume with the fictional example. The seed command previews the record and requires typing `APPROVE`:

```powershell
docker build -t decision-radar:local .
docker run --rm -it --mount type=volume,source=decision-radar-data,target=/data --entrypoint python decision-radar:local -m decision_radar.cli seed
```

The image runs as a non-root user. The named volume persists `/data/decisions.json` between containers; the image does not contain your local store or credentials. A new named volume is initialized from the image's writable `/data` directory. If using a bind mount instead, ensure the directory is writable by UID/GID 10001. Do not mount a sensitive store merely to test the example.

Configure an MCP host that supports launching stdio servers with this entry (merge it into that host's configuration):

```json
{
  "mcpServers": {
    "decision-radar": {
      "command": "docker",
      "args": ["run", "--rm", "-i", "--mount", "type=volume,source=decision-radar-data,target=/data", "decision-radar:local"]
    }
  }
}
```

Use `-i`, not a TTY, for the MCP stdio protocol. The container defaults to read-only. To enable a trusted host to write, insert `"-e", "RADAR_WRITABLE=1"` before the image name; this does **not** implement human approval. Likewise, pass `"-e", "RADAR_ALLOWED_URLS=https://your-approved-source.example/pricing.json"` before the image name to permit an exact source. Multiple URLs are newline-separated. The example URL is a placeholder. The container must have network and DNS access to the approved public HTTPS source.

After building the image, run the opt-in integration test from an environment with the project and test dependencies installed and access to Docker:

```powershell
$env:RADAR_DOCKER_TESTS = '1'
python -m pytest -q tests/test_docker_integration.py
Remove-Item Env:RADAR_DOCKER_TESTS
```

The test uses a uniquely named temporary Docker volume and removes it after the test. It checks stdio discovery, CRUD, persistence across container restarts, read-only denial, a private-address fetch rejection, and the structured dashboard response. It does not verify a live public source or visual rendering. By default this test is skipped in the ordinary suite.

On 2026-12-29, the Docker image was built on a Linux VPS and the full test suite passed, including the opt-in container integration test (22 passed). Tests ran from a disposable Python 3.12 container with the VPS Docker CLI and socket mounted for the test; they did not use the VPS system Python.

The Prefab dashboard was visually checked with the synthetic Orbit example in the official MCP Apps `basic-host` reference host (ext-apps commit `28501ce9f6db6f3adf170915ebdbb2dac6915da3`). The reference host connected through a localhost-only SSH tunnel to a temporary, read-only HTTP probe running in the VPS image. The normal image entry point and container integration test use stdio. This rendering check did not use a conversational agent or a live public source.

Both commands print the complete proposed change and require typing `APPROVE` before saving. To use the example, host `examples/orbit-pricing.json` at a publicly accessible HTTPS URL, update the synthetic example's `source_url` to that URL **before seeding**, and add the exact URL to `RADAR_ALLOWED_URLS`. `example.com` is a placeholder, not a working source. A source must serve `application/json` with a `price` object containing `amount`, `currency`, `unit`, and `period`. The fixture is not a live fetch.

## Tools and permissions

- `get_decision`: read the decision and its audit events.
- `fetch_evidence`: retrieve an approved source, without writing, and compare it with the baseline.
- `create_decision`, `update_decision`, `delete_decision`: create, version-check and update, or delete with a retained tombstone. A read-only server rejects all three.
- `show_decision_radar`: return a Prefab MCP App with saved baseline, observation, review note, and audit events.

The CLI presents changes and requests explicit approval. The MCP server requires the literal approval field `approved`, but **this is not proof of human consent**: an arbitrary local client or model can supply it. Only use a write-enabled server behind a trusted host that independently previews and approves the exact operation, version and patch. The included CLI calls the storage layer directly; it is not an LLM agent or an MCP Apps host. Local stdio and the environment variable are not an authentication boundary. A trusted approval-token mechanism and the Session 3 agent integration remain to be implemented.

The fetcher accepts only exact allowlisted HTTPS URLs without credentials, query strings or fragments. It resolves the host, rejects non-public addresses, pins the connection to a validated address, checks TLS, disallows redirects, and limits time, response size and content type. Source text is untrusted. Only a structured JSON price is extracted. Failed retrieval is reported separately and never persists automatically. Comparison requires matching currency, unit and period; a mismatch requires review. A price difference does not establish a change in a negotiated contract.

The store uses a lock, atomic replacement and optimistic version checks. It is intended for a single local user, not a multi-tenant service. Keep local data and credentials out of Git. The dashboard shows the last **saved** observation; a failed transient fetch does not replace it. It does not yet provide an interactive preview, source health history, or a failure overlay.

Existing assumption IDs, baseline values, baseline dates, and source URLs are immutable. Updates may add assumptions and change review notes or save successful observations, but cannot remove or rename an existing assumption; to record a different baseline or source, add a new assumption with a new ID. Saved observations must contain a complete value, source, UTC timestamp, successful HTTP status, excerpt and extraction method, and the source must match the assumption. Validation checks the supplied provenance's format and consistency; it does not prove that a caller actually fetched the source. A store containing malformed observations or audit events is reported as corrupt and is not reset or automatically migrated; restore or repair it from a trusted backup.

## Demo prompt

> Review our Orbit Cloud vendor decision. Check the pricing source against the recorded assumption, prepare and save a review update with my approval, and show the Decision Radar dashboard.

This prompt requires a compatible agent and UI host that are not included. See [implementation plan](docs/implementation-plan.md) and [product concept](docs/product-concept.md) for the remaining acceptance gates and submission requirements. The included tests use an MCP client without an LLM or network; they do not demonstrate a live fetch or visual rendering.
