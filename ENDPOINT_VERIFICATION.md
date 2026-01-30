# Backend-Frontend Endpoint Verification

This document verifies that all Streamlit dashboard API calls match the FastAPI backend endpoints.

## API Router Configuration
- **Router Prefix**: `/prompts`
- **Base URL**: Configurable in dashboard sidebar (default: `http://localhost:8000`)

## Endpoint Mappings

### ✅ 1. List All Prompts
- **Dashboard Call**: `GET {api_base_url}/prompts`
- **Backend Route**: `GET /prompts` (router prefix: `/prompts`)
- **Full Path**: `GET /prompts`
- **Status**: ✅ MATCH

### ✅ 2. Get Production Prompt by Slug
- **Dashboard Call**: `GET {api_base_url}/prompts/{slug}`
- **Backend Route**: `GET /prompts/{slug}`
- **Full Path**: `GET /prompts/{slug}`
- **Status**: ✅ MATCH

### ✅ 3. Get Evaluation History
- **Dashboard Call**: `GET {api_base_url}/prompts/{slug}/evaluation-history`
- **Backend Route**: `GET /prompts/{slug}/evaluation-history`
- **Full Path**: `GET /prompts/{slug}/evaluation-history`
- **Status**: ✅ MATCH

### ✅ 4. Get Diff (Candidate vs Production)
- **Dashboard Call**: `GET {api_base_url}/prompts/{candidate_id}/diff`
- **Backend Route**: `GET /prompts/{id}/diff`
- **Full Path**: `GET /prompts/{id}/diff`
- **Status**: ✅ MATCH

### ✅ 5. Get Failure Cases
- **Dashboard Call**: `GET {api_base_url}/prompts/{prompt_id}/failure-cases`
- **Backend Route**: `GET /prompts/{id}/failure-cases`
- **Full Path**: `GET /prompts/{id}/failure-cases`
- **Status**: ✅ MATCH

### ✅ 6. Promote Prompt
- **Dashboard Call**: `POST {api_base_url}/prompts/{prompt_id}/promote`
- **Backend Route**: `POST /prompts/{id}/promote`
- **Full Path**: `POST /prompts/{id}/promote`
- **Status**: ✅ MATCH

### ✅ 7. Get Shadow Deployment Logs
- **Dashboard Call**: `GET {api_base_url}/prompts/shadow-deployment/logs?production_prompt_id={id}&limit={limit}`
- **Backend Route**: `GET /prompts/shadow-deployment/logs`
- **Full Path**: `GET /prompts/shadow-deployment/logs`
- **Status**: ✅ MATCH (Fixed - was missing `/prompts` prefix)

### ✅ 8. Trigger Optimization
- **Dashboard Call**: `POST {api_base_url}/prompts/{prompt_id}/optimize`
- **Request Body**: `{"golden_dataset": [...]}`
- **Backend Route**: `POST /prompts/{id}/optimize`
- **Full Path**: `POST /prompts/{id}/optimize`
- **Status**: ✅ MATCH

### ✅ 9. Health Check
- **Dashboard Call**: `GET {api_base_url}/health`
- **Backend Route**: `GET /health` (root level, not under `/prompts`)
- **Full Path**: `GET /health`
- **Status**: ✅ MATCH

## Response Format Verification

### PromptTemplateResponse Schema
The dashboard expects:
- `id`: int
- `slug`: str
- `version`: str
- `template_string`: str
- `input_variables`: Optional[List[str]]
- `output_schema`: Optional[Dict]
- `metadata`: Optional[Dict]
- `is_production`: bool
- `created_at`: datetime
- `updated_at`: datetime

### OptimizationResponse Schema
The dashboard expects:
- `candidate_id`: int
- `candidate_version`: str
- `production_id`: int
- `production_version`: str
- `improvement_percentage`: float
- `rationale`: str
- `evaluation_metrics`: Dict[str, Any]
- `ready_for_promotion`: bool

### DiffResponse Schema
The dashboard expects:
- `candidate`: PromptTemplateResponse
- `production`: PromptTemplateResponse
- `template_diff`: str
- `metrics_comparison`: Dict[str, Any]
- `rationale`: Optional[str]

## Testing Checklist

- [x] All endpoint paths match
- [x] HTTP methods match (GET/POST)
- [x] Request parameters match
- [x] Request body formats match
- [x] Response schemas match
- [x] Health check endpoint added
- [x] Error handling implemented

## Notes

1. The router has prefix `/prompts`, so all routes under the router are automatically prefixed
2. The `/health` endpoint is at the root level (not under `/prompts`)
3. All endpoints use the `api_base_url` from the sidebar configuration
4. The dashboard now includes a health check indicator in the sidebar

