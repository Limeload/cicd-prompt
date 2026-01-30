# CI/CD for Prompts API

A production-ready system for versioning, evaluating, and self-optimizing prompt templates. Treats prompts as versioned code artifacts with automated testing, improvement, and shadow deployment.

## Table of Contents

- [Architecture](#architecture)
- [Features](#features)
- [Quick Start](#quick-start)
- [API Endpoints](#api-endpoints)
- [Evaluation System](#evaluation-system)
- [Self-Improvement Loop](#self-improvement-loop)
- [Shadow Deployment](#shadow-deployment)
- [Database Schema](#database-schema)
- [Configuration](#configuration)

## Architecture

### Core Components

1. **The Registry** - Database schema for versioned prompt templates
2. **The Evaluation Engine** - Multi-layered scoring system (deterministic + LLM-as-a-Judge)
3. **The Self-Improvement Loop** - Automated optimization using meta-prompting
4. **Shadow Deployment** - Real-world testing of candidate prompts
5. **API Endpoints** - FastAPI REST API for prompt management

## Features

- **Versioned Prompts** - Semantic versioning (semver) for prompt templates
- **Production Guardrails** - Blinded testing with LLM-as-a-Judge
- **Self-Optimization** - AI-powered prompt improvement with rationale
- **Strict Validation** - Pydantic v2 for input/output validation
- **Lineage Tracking** - Full history of optimization attempts
- **Shadow Deployment** - Test candidate prompts against real production traffic
- **Batch Processing** - Collects all failures for comprehensive analysis
- **Failure Clustering** - Groups failures by type for efficient optimization
- **Regression Testing** - Ensures new prompts don't break existing functionality

## Quick Start

### Installation

1. **Create virtual environment:**
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

2. **Install dependencies:**
```bash
pip install -r requirements.txt
```

3. **Configure environment:**
```bash
cp .env.example .env
# Edit .env and set your OPENAI_API_KEY
# The .env file is already created with default values
```

4. **Initialize database:**
```bash
python init_db.py
# Or: python -c "from app.core.database import init_db; init_db()"
```

5. **Run the server:**
```bash
./run.sh
# Or: uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000`

6. **Run the Dashboard (Optional):**
```bash
./run_dashboard.sh
# Or: streamlit run dashboard.py --server.port 8501
```

The dashboard will be available at `http://localhost:8501`

### Example Usage

#### 1. Register a New Prompt

```bash
curl -X POST "http://localhost:8000/prompts" \
  -H "Content-Type: application/json" \
  -d '{
    "slug": "customer-support",
    "version": "1.0.0",
    "template_string": "You are a helpful customer support assistant. Answer the following question: {question}",
    "input_variables": ["question"],
    "output_schema": {"type": "string"},
    "metadata": {
      "model_provider": "openai",
      "temperature": 0.7
    },
    "is_production": true
  }'
```

#### 2. Generate with Production Prompt

```bash
curl -X POST "http://localhost:8000/generate/customer-support" \
  -H "Content-Type: application/json" \
  -d '{
    "inputs": {
      "question": "How do I reset my password?"
    }
  }'
```

#### 3. Optimize a Prompt

```bash
curl -X POST "http://localhost:8000/prompts/1/optimize" \
  -H "Content-Type: application/json" \
  -d '{
    "golden_dataset": [
      {
        "input": {"question": "How do I reset my password?"},
        "expected_output": "To reset your password, go to Settings > Security > Reset Password and follow the instructions."
      },
      {
        "input": {"question": "What is your return policy?"},
        "expected_output": "Our return policy allows returns within 30 days of purchase with original receipt."
      }
    ]
  }'
```

#### 4. Compare Candidate vs Production

```bash
curl "http://localhost:8000/prompts/2/diff"
```

#### 5. Get Shadow Deployment Statistics

```bash
curl "http://localhost:8000/prompts/shadow-deployment/statistics?production_prompt_id=1&candidate_prompt_id=2"
```

## API Endpoints

### Prompt Management

- `POST /prompts` - Register a new base prompt
- `GET /prompts` - List all prompts (optionally filtered by slug)
- `GET /prompts/{slug}` - Get production version by slug
- `GET /generate/{slug}` - Execute production prompt (with shadow deployment)
- `POST /prompts/{id}/optimize` - Trigger optimization
- `GET /prompts/{id}/diff` - Compare candidate vs production

### Shadow Deployment

- `GET /prompts/shadow-deployment/logs` - Get shadow deployment logs
- `GET /prompts/shadow-deployment/statistics` - Get aggregated statistics
- `GET /prompts/shadow-mode/comparisons` - Get shadow mode comparisons (legacy)
- `GET /prompts/shadow-mode/statistics` - Get shadow mode statistics (legacy)
- `GET /prompts/{slug}/shadow-mode/candidate` - Get shadow mode candidate

## Evaluation System

The evaluation engine uses a multi-layered approach with LangChain's evaluation patterns:

### 1. Deterministic Checks

- **JSON Schema Validation**: Validates output against JSON schema
- **Regex Pattern Matching**: Validates output against regex patterns
- **Format Compliance**: Checks output format requirements

### 2. LLM-as-a-Judge

**Blinded Evaluation:**
- The judge LLM does NOT know which prompt version generated the output
- Only sees: input, expected output, and actual output
- No prompt template or version information is provided

**Multi-Dimensional Scoring:**
- **Correctness** (0.0-1.0): Factual accuracy and input addressing
- **Relevance** (0.0-1.0): Contextual appropriateness
- **Completeness** (0.0-1.0): Presence of all required information
- **Conciseness** (0.0-1.0): Appropriate detail level
- **Coherence** (0.0-1.0): Internal consistency and structure
- **Format Compliance** (0.0-1.0): Adherence to expected format

**Structured Output:**
- Uses LangChain's `PydanticOutputParser` for consistent responses
- Returns normalized scores (0.0-1.0)
- Provides dimension-level scores plus overall score

### EvaluationResult

```python
{
    "format_pass_rate": 0.95,  # Percentage passing format validation
    "accuracy_score": 0.85,     # Average overall score (0-1)
    "latency": 1.2,             # Average latency in seconds
    "total_tests": 100,
    "passed_tests": 95,
    "judge_scores": [0.8, 0.9, ...],  # Per-test scores
    "dimension_scores": {       # Average per dimension
        "correctness": 0.88,
        "relevance": 0.85,
        ...
    }
}
```

## Self-Improvement Loop

The optimizer implements a sophisticated self-improvement loop with advanced features:

### Optimization Workflow

```
1. Evaluate Current Version
   ↓
2. Batch Processing: Collect ALL failures and successes
   ↓
3. Clustering: Group failures by type, select representatives
   ↓
4. Meta-Optimizer: Analyze representative failures
   ↓
5. Generate Candidate Version
   ↓
6. Evaluate Candidate
   ↓
7. Regression Test: Test candidate on all success cases
   ↓
8. Promotion Check: Must pass regression AND meet thresholds
```

### Advanced Features

#### 1. Batch Processing

Collects **ALL** failure cases from evaluation, not just a subset:
- Tracks both failures and successes
- Success cases used for regression testing
- Complete coverage ensures no failures are missed

#### 2. Failure Clustering

When there are many failures (e.g., 100), the system:
1. **Groups failures by error type**:
   - `json_decode_error`: JSON parsing failures
   - `format_violation`: Generic format issues
   - `correctness_error`: Factually incorrect outputs
   - `incomplete_output`: Missing required information
   - `relevance_error`: Output not relevant to input
   - `low_accuracy`: General quality issues
   - etc.

2. **Selects 3 representative examples** from each cluster:
   - Most severe failure (lowest score)
   - Middle severity failure
   - Least severe failure (but still a failure)

3. **Sends only representative examples** to Meta-Optimizer

**Example:** 100 failures → 3 clusters → 9 examples sent (instead of 100)

#### 3. Regression Testing (Strictness Check)

Before promotion, candidate must:
1. Fix the new failures
2. **Pass ALL cases the old prompt previously got right**

**Promotion Criteria:**
```python
ready_for_promotion = (
    regression_passed["passed"] and  # Must pass regression
    improvement_percentage >= IMPROVEMENT_THRESHOLD and  # Must improve
    format_pass_rate >= MIN_FORMAT_PASS_RATE  # Must meet format requirements
)
```

### Meta-Prompt System

The optimizer uses a structured system prompt:

```
### SYSTEM PROMPT FOR OPTIMIZER
You are a Prompt Optimization Expert. Your goal is to improve an LLM prompt by analyzing its failures.

### TASK
For each failure case, you must:
1. ANALYZE: Identify why the model failed
2. HYPOTHESIZE: What specific instruction can prevent this error?
3. REVISE: Provide a new version of the prompt
4. RATIONALE: Explain your logic in one sentence
```

**Output Format:**
```json
{
  "rationale": "One sentence explanation",
  "improved_prompt": "Complete improved template",
  "change_category": "logic|formatting|tone|instruction"
}
```

## Shadow Deployment

Shadow Deployment allows testing candidate prompts against real production traffic without affecting user experience.

### How It Works

```
User Request → /generate/{slug}
    ↓
1. Execute Production Prompt (synchronous)
    ↓
2. Return Production Response (immediate)
    ↓
3. Background Task: Execute Candidate(s) (asynchronous)
    ↓
4. Background Task: Evaluate Both Outputs
    ↓
5. Background Task: Log to ShadowLogs
```

### Key Features

- **Non-Blocking**: Uses FastAPI BackgroundTasks for async execution
- **Automatic**: Enabled by default, can be disabled per request
- **Multi-Candidate**: Tests all candidate versions simultaneously
- **Scored Comparison**: Evaluates and scores both production and candidate outputs
- **Comprehensive Logging**: Stores outputs, latencies, scores, and comparison metrics

### ShadowLog Schema

```python
{
    "id": int,
    "production_prompt_id": int,
    "candidate_prompt_id": int,
    "input_data": dict,  # JSON
    "production_output": str,
    "candidate_output": str,
    "production_latency": float,  # seconds
    "candidate_latency": float,  # seconds
    "production_score": float,  # 0-1 (evaluated)
    "candidate_score": float,  # 0-1 (evaluated)
    "production_dimension_scores": dict,  # JSON
    "candidate_dimension_scores": dict,  # JSON
    "comparison_result": dict,  # {winner, score_diff, improvement_percent, etc.}
    "candidate_execution_successful": bool,
    "created_at": datetime
}
```

### Statistics Interpretation

**Candidate Win Rate:**
- **> 0.7**: Strong candidate, consider promotion
- **0.5 - 0.7**: Moderate improvement, needs more data
- **< 0.5**: Candidate underperforming, needs optimization

**Average Improvement Percent:**
- **> 10%**: Significant improvement
- **5-10%**: Moderate improvement
- **< 5%**: Marginal improvement

## Database Schema

### PromptTemplates

- `id` - Primary key
- `slug` - Unique identifier (e.g., 'customer-support')
- `version` - Semantic version (e.g., '1.0.0')
- `template_string` - The prompt template
- `input_variables` - JSON array of variable names
- `output_schema` - JSON schema for outputs
- `metadata` - JSON object (model_provider, temperature, etc.)
- `is_production` - Boolean flag
- `created_at`, `updated_at` - Timestamps

### PromptHistory

- `id` - Primary key
- `prompt_template_id` - Foreign key to PromptTemplate
- `parent_id` - Foreign key to parent version (lineage)
- `optimization_rationale` - AI-generated rationale
- `evaluation_metrics` - JSON with format_pass_rate, accuracy_score, latency, dimension_scores
- `created_at` - Timestamp

### ShadowLog

- `id` - Primary key
- `production_prompt_id` - Foreign key to production PromptTemplate
- `candidate_prompt_id` - Foreign key to candidate PromptTemplate
- `input_data` - JSON object with the input
- `production_output` - Output from production prompt
- `candidate_output` - Output from candidate prompt
- `production_latency` - Latency of production execution
- `candidate_latency` - Latency of candidate execution
- `production_score` - Evaluation score for production (0-1)
- `candidate_score` - Evaluation score for candidate (0-1)
- `production_dimension_scores` - JSON with dimension scores
- `candidate_dimension_scores` - JSON with dimension scores
- `comparison_result` - JSON with comparison metrics
- `candidate_execution_successful` - Boolean
- `created_at` - Timestamp

## Configuration

Create a `.env` file:

```env
DATABASE_URL=sqlite:///./prompt_cicd.db
OPENAI_API_KEY=your-api-key-here
JUDGE_MODEL=gpt-4o
GENERATION_MODEL=gpt-4o-mini
IMPROVEMENT_THRESHOLD=0.10
MIN_FORMAT_PASS_RATE=0.95
```

### Configuration Options

- `DATABASE_URL`: Database connection string (SQLite for local dev, PostgreSQL for production)
- `OPENAI_API_KEY`: OpenAI API key for LLM access
- `JUDGE_MODEL`: Model for LLM-as-a-Judge evaluation (default: "gpt-4o")
- `GENERATION_MODEL`: Model for prompt execution (default: "gpt-4o-mini")
- `IMPROVEMENT_THRESHOLD`: Minimum improvement percentage for promotion (default: 0.10 = 10%)
- `MIN_FORMAT_PASS_RATE`: Minimum format pass rate for promotion (default: 0.95 = 95%)

## Dashboard

The Streamlit dashboard provides a visual interface for managing prompts and viewing evaluation results.

### Features

**Registry Tab:**
- View all prompts in a table
- Filter by slug
- Toggle production status
- View template details and metadata

**Evaluation Tab:**
- View recent test runs
- See pass/fail status with color coding
- Summary metrics (total, passed, avg accuracy, avg latency)
- Detailed evaluation metrics

**Optimization Tab:**
- View AI-generated rationales for improvements
- Compare evaluation metrics between versions
- Visual diff viewer showing template changes
- Side-by-side template comparison

### Running the Dashboard

```bash
./run_dashboard.sh
# Or: streamlit run dashboard.py --server.port 8501
```

Access at `http://localhost:8501`

## Project Structure

```
cicd-prompts/
├── app/
│   ├── api/
│   │   └── prompts.py          # FastAPI endpoints
│   ├── core/
│   │   ├── config.py           # Configuration
│   │   └── database.py         # Database setup
│   ├── models/
│   │   ├── prompt_template.py  # PromptTemplates model
│   │   ├── prompt_history.py   # PromptHistory model
│   │   ├── shadow_logs.py      # ShadowLog model
│   │   └── shadow_mode.py      # ShadowModeComparison model
│   ├── schemas/
│   │   └── prompt.py           # Pydantic schemas
│   ├── services/
│   │   ├── evaluator.py        # Evaluation engine
│   │   ├── optimizer.py        # Self-improvement loop
│   │   ├── shadow_deployment_service.py  # Shadow deployment
│   │   └── shadow_mode_service.py        # Shadow mode (legacy)
│   └── main.py                 # FastAPI app
├── dashboard.py                # Streamlit dashboard
├── requirements.txt
├── README.md
├── init_db.py
├── run.sh
└── run_dashboard.sh
```

## Production Guardrails

- **Blinded Testing**: Judge doesn't know which version generated which response
- **Pydantic Validation**: Strict input/output validation
- **Logging**: All promotion events logged with rationale
- **Regression Testing**: Ensures no breaking changes
- **Shadow Deployment**: Real-world testing before promotion

## Best Practices

1. **Monitor Statistics**: Regularly check shadow deployment and optimization statistics
2. **Review Logs**: Periodically review shadow logs and optimization results
3. **Set Thresholds**: Define promotion criteria based on win rate and improvement
4. **Regression Testing**: Always ensure candidates pass regression tests
5. **Clustering**: Monitor which error types are most common
6. **Cost Management**: Evaluation can be expensive; consider sampling if needed

## License

MIT
# cicd-prompt
