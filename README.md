# CampaignForge AI

### Evidence-Driven Marketing Intelligence & Agentic AI

CampaignForge AI is an intelligent marketing decision-making system that combines agentic AI, multimodal analysis, structured data retrieval and deterministic financial calculations to help businesses understand campaign performance and make better advertising decisions.

I developed this project during the HackerRank Orchestrate December 2026 hackathon to explore how AI agents can solve complex business problems using real evidence rather than relying entirely on language model predictions.

The main idea behind CampaignForge is simple: AI should not just generate recommendations. It should understand the available evidence, validate its decisions and explain why a particular recommendation makes sense.

## Project Overview

Marketing campaigns generate large amounts of data across advertisements, audiences, placements, conversion reports, creative assets and experimentation results.

Manually analysing these different sources becomes difficult, especially when decisions involve multiple business constraints and limited budgets.

CampaignForge AI addresses this problem by bringing these data sources together through an intelligent agent that can retrieve relevant information, calculate performance metrics, analyse advertising creatives and recommend evidence-backed marketing decisions.

The system was designed around a challenge involving 30 marketing campaigns and 500 marketing decision requests.

## Key Features

- **Agentic AI Orchestration:** A custom tool-calling agent that retrieves evidence, understands campaign requirements and generates contextual recommendations.

- **Intelligent Evidence Retrieval:** Retrieves relevant campaign information from multiple SQLite databases, structured reports and campaign briefs.

- **Campaign Performance Analysis:** Calculates advertising metrics using deterministic Python logic instead of relying on the LLM for numerical accuracy.

- **Budget Allocation:** Recommends budget distributions while respecting spending limits, advertisement eligibility and campaign objectives.

- **Multimodal Creative Analysis:** Analyses advertising images and videos to identify creative characteristics and support improvement recommendations.

- **A/B Testing Analysis:** Evaluates available experimentation evidence and supports recommendations for future advertising tests.

- **Time-Aware Decision Making:** Uses reporting cutoff dates to avoid introducing information that was unavailable when a decision needed to be made.

- **Evidence-Backed Recommendations:** Connects marketing decisions to relevant campaign data and supporting evidence.

- **Structured Output Generation:** Converts agent decisions into validated, machine-readable outputs.

- **Fault Tolerance:** Implements retry mechanisms, checkpoint recovery and caching to handle API failures and interrupted executions.

- **Evaluation and Observability:** Tracks model usage, execution traces, validation results and regression tests.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Core application and agent development |
| Google Gemini | Contextual reasoning and multimodal analysis |
| Google GenAI SDK | LLM integration and tool calling |
| SQLite | Structured campaign data retrieval |
| SQL | Evidence extraction and filtering |
| JSON | Structured agent responses |
| CSV | Input requests and final decision outputs |
| hashlib / SHA-256 | Content-based caching |
| unittest | Automated regression testing |
| Git and GitHub | Version control |
| Cursor and VS Code | Development and debugging |
| PowerShell | Local execution and automation |

## System Architecture

CampaignForge follows a hybrid architecture that combines language model intelligence with deterministic business logic.

```text
Marketing Decision Request
           |
           v
    Agent Orchestrator
           |
           v
    Evidence Retrieval
    |       |        |
 Campaign  SQLite   Media
 Briefs    Reports  Assets
    |       |        |
           v
    Evidence Processing
           |
           v
    Gemini AI Reasoning
           |
           v
    Deterministic Engines
    |       |        |
 Metrics  Budget   Constraint
 Engine   Engine   Validation
           |
           v
    Decision Validation
           |
           v
    Structured Output
           |
           v
 Evaluation and Usage Tracking
```

Rather than allowing the language model to control every calculation, the system separates contextual reasoning from numerical and financial operations.

This approach improves reliability and makes the resulting decisions easier to validate.

## How It Works

### 1. Understanding the Request

The agent receives a marketing decision request containing campaign information, business objectives, reporting dates and relevant constraints.

It identifies what information is required before making a recommendation.

### 2. Retrieving Evidence

The agent retrieves information from campaign briefs and structured SQLite databases.

Depending on the request, this can include advertisement performance, delivery reports, conversion outcomes, secondary metrics, budget limits, experiment results and video segment metrics.

The retrieval layer applies reporting cutoff dates and resolves relevant report revisions.

### 3. Processing Campaign Metrics

The retrieved evidence is processed using deterministic Python functions.

The system distinguishes between confirmed values, pending information, unavailable data and projected results.

This is important because missing information should not automatically be interpreted as zero.

### 4. AI Reasoning

Gemini is used to understand campaign context, interpret retrieved evidence and generate recommendations.

The agent can call additional tools when more information is required.

The language model focuses primarily on contextual understanding, creative interpretation and recommendation reasoning.

### 5. Multimodal Creative Analysis

CampaignForge supports the analysis of advertising images and videos.

The system uses visual evidence to understand creative characteristics and support recommendations related to messaging, presentation and advertising effectiveness.

Content-based caching helps avoid unnecessary repeated analysis of the same media assets.

### 6. Budget Optimization

A deterministic allocation engine evaluates eligible advertisements and spending constraints.

The system uses campaign objectives and available performance evidence to recommend budget distributions.

Financial calculations are handled separately from the language model, with cent-level allocation logic to improve consistency.

When available evidence does not justify additional spending, the system can leave part of the budget unallocated.

### 7. Experimentation and Comparisons

The agent evaluates available A/B testing evidence and advertisement comparisons.

It distinguishes between completed experiments and proposed future tests.

Recommendations consider available evidence, campaign requirements and practical testing constraints.

### 8. Validation and Output Generation

Before generating the final response, the system validates the recommendation against the relevant business rules and output requirements.

Validated decisions are converted into structured JSON fields and CSV records.

### 9. Evaluation and Monitoring

The evaluation pipeline checks structural correctness, evidence coverage and business constraints.

Execution traces and model usage information help identify failures, understand agent behaviour and improve the implementation.

## Why I Used a Hybrid Agent Architecture

One of the main challenges I encountered was deciding which operations should be handled by AI and which should remain deterministic.

Language models are useful for understanding complex instructions, interpreting creative content and generating contextual explanations. However, financial calculations and strict business constraints require predictable behaviour.

To address this, I implemented a custom single-orchestrator architecture supported by specialized tools and deterministic processing engines.

This allowed me to combine the flexibility of an AI agent with the reliability of traditional software engineering.

## Reliability and Error Handling

During development, I encountered practical challenges involving API rate limits, repeated model calls, incomplete evidence and interrupted execution.

To improve reliability, the system incorporates:

- Retry and backoff mechanisms for temporary API failures.
- Content-based caching for repeated media analysis.
- Checkpoint-based execution recovery.
- Structured response validation.
- Model usage and token tracking.
- Regression testing for critical business logic.
- Evidence and constraint validation.

These mechanisms were particularly important when processing hundreds of marketing requests.

## Testing and Evaluation

The project includes automated regression tests covering important parts of the evidence retrieval, metric calculation, budget allocation and validation workflows.

The system was developed to process the challenge's 500 scored marketing requests.

The evaluation workflow checks output structure, evidence availability and business constraints. It also identifies cases that require further review.

Automated validation does not guarantee that every marketing recommendation is semantically correct or globally optimal. Creative interpretation and causal reasoning may still require human review.

No official competition ranking or accuracy score is claimed in this repository.

## Getting Started

### Prerequisites

- Python 3.12
- Git
- A supported Google Gemini API key
- Compatible campaign data and media assets

Clone the repository:

```bash
git clone https://github.com/KoushikN01/CampaignForge-AI.git
cd CampaignForge-AI
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate the environment on Windows:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install the dependencies using the dependency file included in the repository.

Configure your Gemini API credentials using the provided environment configuration template.

The original implementation uses the following entry point from the repository root:

```bash
python code/main.py
```

Compatible input data must be available before running the complete evaluation workflow.

## Data Availability

This project was originally developed using the HackerRank Orchestrate challenge dataset.

The original competition datasets, campaign databases, media assets, private transcripts and credentials are not distributed as part of this portfolio repository.

The source code is shared to demonstrate the engineering approach, agent architecture and implementation.

## Challenges and Learnings

Building CampaignForge helped me understand that developing an AI agent involves much more than connecting an application to a language model.

Some of my key learnings include:

- Designing tools that retrieve relevant and reliable evidence.
- Separating AI reasoning from deterministic calculations.
- Handling incomplete and time-sensitive business information.
- Integrating multimodal models with structured data.
- Managing API quotas and execution costs.
- Building recovery mechanisms for long-running workflows.
- Validating AI-generated decisions against business rules.
- Understanding the limitations of automated evaluation.

This project gave me practical experience in building an end-to-end agentic AI system for a complex business use case.

## Future Improvements

- Independent evaluation of recommendation quality.
- Improved mathematical budget optimization.
- Provider-independent LLM integration.
- Parallel execution with controlled API concurrency.
- Human review workflows for uncertain recommendations.
- Interactive marketing analytics dashboard.
- Deployment as a scalable backend service.

## About the Developer

**Koushik N V**

MCA Graduate | Python Developer | Agentic AI & Generative AI Enthusiast

I enjoy building practical AI-powered applications that combine intelligent reasoning, backend engineering and real-world problem-solving.

CampaignForge AI represents my interest in developing AI systems that go beyond conversational responses and support meaningful, evidence-driven decisions.

- GitHub: https://github.com/KoushikN01
- LinkedIn: https://www.linkedin.com/in/koushik-n-v/

## Acknowledgements

Developed as part of the HackerRank Orchestrate December 2026 hackathon.

Thanks to HackerRank for providing a challenging opportunity to explore agentic AI, multimodal reasoning and real-world marketing decision-making.

This repository is a portfolio presentation of my implementation and learning experience.