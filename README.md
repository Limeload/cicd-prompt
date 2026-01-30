# LLM Prompt Management & Optimization System

A FastAPI-based system for managing, evaluating, and optimizing LLM prompts with built-in cost control, caching, and safe deployment mechanisms.

## Features

- **Prompt Template Management**: Version control for LLM prompts with semantic versioning
- **Multi-Layer Evaluation**: Deterministic checks and LLM-as-a-Judge evaluation with blinded comparison
- **Self-Improving Prompts**: Automatic optimization suggestions based on performance delta
- **Shadow Deployment**: Test new versions without affecting production
- **Cost Management**: Token-based cost estimation and tracking with budget controls
- **Response Caching**: Reduce API calls through intelligent in-memory caching (optional Redis)
- **Safe Promotion**: Audit-logged version promotion and rollback with performance tracking

## Quick Start

```bash
./run.sh
```

This starts the FastAPI server at `http://localhost:8000` with interactive API documentation available at `/docs`.

## Architecture

### Core Components

- **app/models/**: Database models for prompts, evaluations, versioning, and audit logs
- **app/services/**: Business logic for evaluation, optimization, caching, and cost estimation
- **app/api/prompts.py**: REST endpoints for prompt management and operations
- **app/core/config.py**: Configuration management and environment variables
- **app/schemas/**: Pydantic models for request/response validation

### Key Services

**Evaluator Service**: Multi-layer evaluation pipeline combining deterministic checks with LLM-as-a-Judge scoring
**Optimizer Service**: Generates improvement suggestions based on evaluation feedback
**Cache Service**: In-memory caching with TTL support for reducing redundant API calls
**Cost Estimator**: Tracks token usage and estimates API costs for optimization operations

## API Endpoints

### Prompt Management
- `POST /prompts/` - Create new prompt
- `GET /prompts/` - List all prompts
- `GET /prompts/{id}` - Get specific prompt
- `PUT /prompts/{id}` - Update prompt
- `DELETE /prompts/{id}` - Delete prompt

### Evaluation
- `POST /prompts/{id}/evaluate` - Run evaluation pipeline
- `GET /prompts/{id}/evaluations` - List evaluations

### Optimization
- `POST /prompts/{id}/optimize` - Generate optimization suggestions
- `GET /prompts/{id}/optimizations` - List suggestions

### Versioning & Deployment
- `POST /prompts/{id}/promote` - Promote version to production
- `POST /prompts/{id}/rollback` - Rollback to previous version
- `GET /prompts/{slug}/promotion-history` - View promotion audit log

### Cost Management
- `POST /prompts/{id}/estimate-optimization-cost` - Pre-estimate costs
- `GET /prompts/cost/summary` - View cost tracking summary

### Shadow Deployment
- `POST /prompts/{id}/shadow-deploy` - Deploy new version in shadow mode
- `GET /prompts/{id}/shadow-logs` - Retrieve shadow deployment logs

## Configuration

Key environment variables in `app/core/config.py`:

```
OPENAI_API_KEY              # OpenAI API key
DATABASE_URL                # Database connection string
ENABLE_CACHE               # Enable response caching
CACHE_TTL_SECONDS         # Cache entry lifetime (default: 3600)
USE_REDIS_CACHE           # Use Redis instead of in-memory cache
ENABLE_COST_ESTIMATION    # Enable cost tracking
MAX_OPTIMIZATION_COST     # Maximum spend per optimization cycle
SHADOW_MODE_ENABLED       # Enable shadow deployment testing
```

## Database

The system uses SQLAlchemy ORM with support for SQLite (development) and PostgreSQL (production).

### Core Tables
- `prompt_templates` - Prompt versions with metadata
- `evaluations` - Evaluation results and scores
- `optimizations` - Improvement suggestions
- `promotion_audit_logs` - Version promotion/rollback history
- `shadow_logs` - Shadow deployment test results

Initialize database:
```bash
python init_db.py
```

## Development

Install dependencies:
```bash
pip install -r requirements.txt
```

Run tests:
```bash
python -m pytest
```

View API documentation:
Navigate to `http://localhost:8000/docs` when server is running.

## Production Deployment

The system includes cost controls and safe deployment mechanisms:

1. **Cost Limits**: Set `MAX_OPTIMIZATION_COST` to control spending per optimization
2. **Safe Promotion**: All version promotions are audit-logged with before/after performance comparison
3. **Rollback Capability**: Instantly revert to previous versions if issues arise
4. **Caching**: Enable Redis caching in production to reduce API costs

## Monitoring

- Promotion audit logs track all version changes with rationale
- Cost summary endpoint provides spending insights
- Shadow deployment logs track production behavior without affecting results
- Evaluation history enables performance trend analysis


