# CampaignForge AI

### Evidence-Driven Agentic Marketing Decision System

HackerRank Orchestrate December 2026 — Are the Campaigns Working?

## Overview

CampaignForge AI is an LLM-powered marketing decision agent that analyzes campaign briefs, advertisement performance, reporting windows, financial constraints, audience eligibility, historical experiments and multimedia advertisements.

The system combines agentic tool calling with deterministic calculations and validation to produce evidence-backed marketing recommendations.

The objective is to help marketing teams decide where to allocate their next advertising dollar while respecting client-specific business constraints.

## Key Features

- Genuine LLM-powered agent reasoning and tool calling.
- Read-only SQLite evidence retrieval.
- Reporting cutoff and settlement-window awareness.
- Distinction between missing, pending and confirmed-zero measurements.
- Deterministic marketing and financial metric calculations.
- Budget allocation with spending and capacity constraints.
- Historical A/B comparison analysis.
- Image, video and carousel analysis.
- Content-addressed multimedia caching.
- Structured JSON output validation.
- Checkpoint-based execution and recovery.
- API retry handling and cumulative usage tracking.
- Evidence provenance and execution traces.

## Architecture

```mermaid
flowchart TD
    A[Marketing Request] --> B[CampaignForge Agent]
    B --> C[Gemini LLM]
    C --> D[Marketing Tool Registry]
    D --> E[Read-only SQLite Retrieval]
    D --> F[Campaign Briefs]
    D --> G[Multimodal Analysis]
    E --> H[Evidence Resolution]
    F --> H
    H --> I[Performance Engine]
    I --> J[Constraint Engine]
    J --> K[Budget Optimizer]
    G --> L[Structured Recommendations]
    K --> L
    C --> L
    L --> M[Output Validator]
    M --> N[Checkpoint Storage]
    N --> O[output.csv]
    O --> P[Local Evaluation]
    B --> Q[Execution Traces]
    G --> Q
```

The LLM selects evidence tools and generates qualitative recommendations. Deterministic Python components calculate performance metrics, resolve constraints and construct budget allocations.

This separation reduces arithmetic errors and prevents unrestricted model-generated allocations from bypassing budget validation.

## Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python 3.12 |
| LLM provider | Google Gemini API |
| Model | gemini-3.5-flash-lite |
| Database | SQLite |
| Agent orchestration | Custom Python tool-calling loop |
| Multimedia analysis | Gemini multimodal capabilities |
| Configuration | python-dotenv |
| Validation | Python validation and Pydantic dependency |
| Testing | unittest |
| Output | CSV and structured JSON |
| Observability | JSON and JSONL execution traces |

## Project Structure

```text
code/
├── agents/
│   ├── llm_client.py
│   ├── marketing_agent.py
│   ├── structured_agent.py
│   ├── tool_registry.py
│   ├── compact_evidence.py
│   ├── reliability.py
│   └── media_analyzer.py
├── engine/
│   ├── metrics.py
│   ├── performance.py
│   ├── financial.py
│   ├── constraints.py
│   ├── analysis.py
│   ├── optimizer.py
│   ├── validator.py
│   └── output_builder.py
├── tools/
│   ├── database.py
│   ├── requests.py
│   ├── briefs.py
│   ├── retrieval.py
│   ├── evidence.py
│   └── media.py
├── prompts/
├── tests/
├── traces/
├── evaluation/
│   ├── main.py
│   ├── evaluation.md
│   ├── usage_report.py
│   └── usage_report.md
├── config.py
├── main.py
├── requirements.txt
└── README.md
```

Runtime cache and checkpoint directories are created during execution and are not required in the submission archive.

## Installation

Place the solution's code directory inside the official HackerRank challenge repository alongside the original dataset.

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r code/requirements.txt
```

Create a `.env` file at the repository root with the following configuration:

```dotenv
GEMINI_API_KEY=YOUR_API_KEY
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_TEMPERATURE=0.1
GEMINI_MAX_OUTPUT_TOKENS=8192
GEMINI_MAX_TOOL_ROUNDS=4
GEMINI_MAX_RETRIES=3
```

Use a valid, authorized Gemini API credential. Never commit or include credentials in submission archives.

## Running the Agent

Check API connectivity:

```powershell
cd code
python -X utf8 -m agents.check_api
```

Run a small sample:

```powershell
python -X utf8 main.py --sample --limit 3
```

Run all scored requests:

```powershell
$env:CAMPAIGNFORGE_RUN_ID = "campaignforge-final-v1"
python -X utf8 main.py --resume --delay 5
```

The batch runner generates `output.csv` at the repository root when all 500 scored cases complete.

Incomplete runs produce a partial CSV and retain completed checkpoints.

The resume option reuses existing valid checkpoints and retries incomplete cases.

## Evidence and Decision Pipeline

1. Load the marketing request and campaign brief.
2. Retrieve relevant advertisement scopes and delivery records.
3. Apply the request's reporting cutoff.
4. Resolve revised outcome reports and secondary measurements.
5. Reconstruct historical performance and financial metrics.
6. Evaluate advertisement eligibility and spending constraints.
7. Calculate deterministic budget allocations.
8. Allow the LLM to retrieve additional comparison, peer and media evidence.
9. Generate structured creative and experiment recommendations.
10. Validate evidence identifiers and output structure.
11. Save the output and execution trace.

## Budget Optimization

The optimizer ranks eligible advertisement-scope candidates according to the requested objective:

- Cost per outcome.
- Maximum confirmed outcomes.
- Net financial value.

Allocations are constrained by the available budget, scope-level spending limits, advertisement-level limits and remaining delivery capacity.

Pending or unavailable evidence is not automatically treated as zero.

The optimizer uses historical performance as a projection basis and assumes approximately linear efficiency within applicable spending limits.

## Multimodal Analysis

The media subsystem processes actual local images and videos from the original dataset.

Carousel advertisements are handled as ordered collections of individual media files.

Analysis results are cached using content hashes, model identity and prompt configuration to reduce repeated API requests.

Media evidence references are validated against retrieved identifiers. Valid identifiers establish provenance but do not independently guarantee that every visual interpretation is correct.

## Testing

Run the regression suite:

```powershell
python -m unittest discover -s tests -v
```

Verified development results:

| Measurement | Result |
|---|---:|
| Campaign briefs | 30 |
| SQLite databases | 8 |
| Database records | 11,975 |
| Relationship integrity checks | 14,922 |
| Detected dataset integrity issues | 0 |
| Worked-example allocation matches | 37/37 |
| Unique media files | 88 |
| Regression tests passed | 188/188 |
| Scored requests completed | 500/500 |
| Duplicate scored case IDs | 0 |
| Final execution failures | 0 |

Worked-example allocation matches measure allocation agreement, not complete answer correctness.

## Local Evaluation

```powershell
python -X utf8 -m evaluation.main --input ../output.csv --report evaluation/evaluation.md
```

Final local evaluation:

- Expected cases: 500
- Evaluated cases: 500
- Coverage errors: 0
- PASS: 0
- FAIL: 0
- REVIEW_REQUIRED: 500

The evaluator checks output structure, evidence identifiers, reconstructed metrics, eligibility and allocation constraints.

The REVIEW_REQUIRED verdict acknowledges that semantic correctness and objective optimality have not been independently established.

These results are not official HackerRank scores.

## API Usage

The cumulative scored run used the Google Gemini API with gemini-3.5-flash-lite.

| Measurement | Result |
|---|---:|
| API attempts | 2,178 |
| Successful calls | 1,708 |
| Failed attempts | 470 |
| Input tokens | 6,237,594 |
| Output tokens | 481,351 |
| Total tokens | 6,718,945 |
| Cached input tokens | 40,311 |
| Average tokens per successful call | 3,933.81 |
| Distinct scored cases with API activity | 500 |

The usage report includes repeated attempts and recovery sessions associated with the scored run ID.

Verified billing costs were unavailable. Previously cached development-time media analysis may have additional costs.

## Reliability and Recovery

During full execution, the system encountered API quota interruptions, malformed structured responses and evidence validation failures.

Completed checkpoints were preserved during recovery.

A persistent carousel evidence validation issue was resolved by registering individual media paths from retrieved multiline media records while retaining rejection of unknown identifiers.

The final scored run completed all 500 cases without manually editing the generated answers.

## Known Limitations

- Historical performance may not accurately predict future marginal performance.
- The greedy allocation strategy does not independently establish optimality for every possible nonlinear constraint.
- The local evaluator shares components with the solution's evidence and constraint engine.
- Qualitative recommendations and visual interpretations require independent semantic review.
- Proposed experiment cost and scheduling feasibility are not comprehensively calculated.
- Persistent daily API quota exhaustion requires manual intervention.
- Checkpoint compatibility is not fully version-aware.
- Actual provider billing charges were not independently verified.

## Dataset Integrity

The original challenge dataset is accessed in read-only mode by the evidence retrieval system.

No tracked dataset modifications were detected during final verification.

The solution does not use hardcoded scored-case answers or manually patched output rows.

## Development and Execution Evidence

The submission includes genuine execution traces, evaluation results and API usage records.

Development decisions, errors, corrections and recovery steps are documented in the append-only development log.

## Author

Koushik N V

CampaignForge AI — HackerRank Orchestrate December 2026