# AuthorityLab — Local CRM Verification Research Software + Website

**Version:** 1.0.0  
**Purpose:** Inspect and test authority-grounded decisions and policy-constrained actions using the exact fictional CRM corpus and executable policy machinery from the supplied `Technical.zip` archive.

AuthorityLab is a tool for studying policy constrained artificial intelligence (AI) decision making in presence of contradictory information in customer relationship management (CRM). It offers features like policy execution, evidence checking based on authority, proposal checking, limited repair and experiment execution options.

AuthorityLab is a **local research application**, not a deployed CRM product or hosted website. It is a Python program that serves a browser-based interface on your own computer. It supports manual deterministic verification without internet access and optional inference through a separately installed local Ollama model.

## Start in Windows (simplest)

1. Extract **the entire ZIP** to a folder on your computer. Do not run the Python scripts directly inside the ZIP.
2. Install **Python 3.10 or newer**. During installation enable **Add Python to PATH**.
3. Double-click `START_WINDOWS.bat` (or open a terminal inside this folder and run `python launcher.py`).
4. If the browser does not open, visit **http://127.0.0.1:8765**.
5. Use **Case explorer** to select a synthetic case, **Verification lab** to test decision/action pairs, and **Policy catalogue** to inspect the exact rules.
6. Stop the local server by closing its terminal or pressing Ctrl+C.

### macOS / Linux

```bash
python3 launcher.py
```

Alternatively run `bash START_MAC_LINUX.sh`.

No `pip install` is needed for the **website, offline verification, or CLI**. Python's standard library serves the website and executes the supplied policy logic. The optional local LLM branch requires Ollama running separately.

## What is included and what works

| Feature | Offline | Requires Ollama |
|---|:---:|:---:|
| Overview with **manuscript-reported** E0–E6 results | Yes | No |
| Inspect 2,500 source synthetic records and pre-built 1,012 full evidence variants | Yes | No |
| Browse 15 smoke / 67 pilot / 1,012 full benchmark variants | Yes | No |
| Explore four evidence documents and note conflict types | Yes | No |
| Calculate policy action from authoritative CRM fields | Yes | No |
| Verify user-entered decisions/actions using original deterministic policy checker | Yes | No |
| Explore all 25 actual synthetic policy families | Yes | No |
| Export the active benchmark profile to CSV | Yes | No |
| Run a single E0 rule-oracle example | Yes | No |
| Run a single E1/E2/E3/E4/E6 model experiment using provided `src/experiments.py` | No | Yes |
| Execute original offline engineering tests | Yes | No |

**Not implemented:** a hosted production service, real CRM connectors, live action execution, an independent retrieval index, an autonomous multi-agent planning graph, batch experiment scheduling in the UI, and independent expert assessment of the synthetic business rules. The source research holds four documents per case in an evidence packet, rather than measuring retrieval accuracy; this software retains that design.

## Optional local AI model — Ollama

1. Install Ollama from <https://ollama.com/download>.
2. In a terminal, check `ollama list` for locally installed models.
3. Open `config.json`. Set `model` to **the exact model installed** (the supplied source default is `qwen3.5:9b`).
4. Ensure Ollama is running at `http://localhost:11434` (the default in `config.json`).
5. In the website open **Verification lab**, select an experimental arm and choose **Run this case**. The application checks availability before asking the model to perform work.

No model weights are bundled, and the software does **not download** or install a model for you. Local inference may need sufficient RAM/VRAM. E0 requires no model. The original model interface uses `src/model.py` and sends prompts only to the configured Ollama endpoint. The UI intentionally does not save a new publication result or alter the archived research metrics.

**Important E3 interpretation:** The verifier evaluates authoritative source lines, derives the expected policy result, and supplies the **required decision and action** in the repair feedback. The high reported repair correctness therefore demonstrates **answer-guided policy-assisted correction**, not independent answer discovery. See `src/experiments.py` and `research/reported_results.json`.

## Command-line research software

Start the website on a different localhost port:

```bash
python launcher.py --port 8989 --no-browser
```

Check all packaged benchmark profiles and the policy engine:

```bash
python launcher.py --check
```

List some full-profile case IDs:

```bash
python launcher.py --list --profile full
```

Inspect a valid decision/action pair using the deterministic verifier:

```bash
python launcher.py --verify SCN-CPQ-01-022__clean --profile full --decision REPLACE_WITH_CASE_DECISION --action REPLACE_WITH_CASE_ACTION
```

The case ID in this example exists in the full profile; replace the decision and action placeholders with values shown in the website for that specific case. The application will reject mismatched proposals.

Run the offline engineering tests:

```bash
python -m unittest discover -s tests -v
```

## API endpoints for software reuse

The server binds only to `127.0.0.1` and has no external authentication. **Do not expose it directly to the internet**.

- `GET /api/health` — server status and application metadata.
- `GET /api/overview` — archived-paper-reported results and profile counts.
- `GET /api/cases?profile=full&domain=service&variant=decision_changing&page=1` — paginated filtered evidence variants.
- `GET /api/case?profile=full&id=CASE_ID` — evidence inspection (includes policy oracle by design).
- `GET /api/policies` — original policy text for 25 families.
- `POST /api/verify` — compare a proposed decision/action against the ordered synthetic policy.
- `POST /api/run` — run a single original E0/E1/E2/E3/E4/E6 experiment; Ollama required except E0.
- `GET /api/export?profile=full` — CSV export of the selected benchmark and policy oracle.
- `GET /api/ready` — verify packaged data integrity against expected counts.
- `GET /api/ollama` — local model readiness check (can be unavailable; offline features still work).

Example API input:

```json
{
  "profile": "full",
  "item_id": "<case ID from /api/cases>",
  "proposal": {"decision": "continue", "action": "continue_service_assessment"}
}
```

API success is **relative to the benchmark oracle**, which uses the same policy rules as the checker. An accepted action in this application is not a legal, regulatory, or business authorization.

## Folder guide

```text
AuthorityLab_Application/
  launcher.py                  # Website server and CLI entry point
  START_WINDOWS.bat            # Double-click Windows start
  START_MAC_LINUX.sh          # macOS/Linux start helper
  config.json                  # Original Ollama model parameters
  software/
    engine.py                  # Scenario access, deterministic verifier, optional experiment adapter
    server.py                  # Local JSON API and static website server
  website/
    index.html                 # Responsive five-section frontend
    styles.css                 # Design system; works offline
    app.js                     # Frontend interactions and data binding
  src/                         # Unmodified primary research modules from Technical.zip
    policy.py, benchmark.py, experiments.py, model.py, analysis.py
  data/nexaserve_v13_2500.jsonl # Supplied fictional corpus
  benchmarks/{smoke,pilot,full}/ # Original generated evidence variants + manifest
  docs/                        # Original experiment matrix and policy catalogue
  research/
    reported_results.json      # Transcribed from supplied manuscript; not re-run by app
    archive_exports/           # Selected source archival E0/E3 summary/manifests
  tests/                       # Offline engineering and app API tests
```

## Provenance and research validity

- **Primary source:** user-supplied `Technical.zip`, including the v1.3 dataset and source modules. The `src/` algorithm modules are retained from that archive. The copied `tests/test_pipeline.py` fixture uses the current `authority-extract-v2` stage prefix; the original fixture referenced `authority-extract-v1` and failed two tests without the compatibility change.
- **Experimental display values:** `research/reported_results.json` are explicitly marked **manuscript-reported** and originate from *Authority-Grounded Verification and Bounded Repair for Policy-Constrained CRM Decisions under Conflicting Evidence* (draft supplied in conversation, 27 October 2026). This app does not assert independent replication of all the reported results.
- **Source internal validation:** the provided policy engine and source corpus define the benchmark gold labels. Agreement with these labels is internal consistency, not external business-rule validation.
- **Privacy:** the included corpus is synthetic. The server has no analytics/telemetry and does not transmit data except the prompts sent to your configured **local** Ollama instance when you explicitly run a model task. No real CRM integration is provided.
- **Availability and release:** no third-party publishing, public repository, or hosting has been set up. Software publication quality still requires sustained engineering review, independent verification, versioned releases and appropriate licenses or permissions.

## External technical documentation

- Ollama local Chat API: <https://docs.ollama.com/api/chat>
- Python HTTP server API: <https://docs.python.org/3/library/http.server.html>
- Python unittest API: <https://docs.python.org/3/library/unittest.html>

### Academic use

This is a research demonstration derived from an existing experiment; describe it as an **implementation and exploration tool for controlled policy verification**. Do not present generated success indicators as new experimental evidence, and do not describe the website's controls as performing live CRM actions.
