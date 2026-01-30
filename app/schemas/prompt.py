"""
Pydantic schemas for prompt templates.
"""
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional, List, Dict, Any
from datetime import datetime


class PromptTemplateCreate(BaseModel):
    """Schema for creating a new prompt template."""
    slug: str = Field(..., description="Unique identifier for the prompt (e.g., 'customer-support')")
    version: str = Field(..., description="Semantic version (e.g., '1.0.0')")
    template_string: str = Field(..., description="The prompt template with placeholders")
    input_variables: Optional[List[str]] = Field(None, description="List of input variable names")
    output_schema: Optional[Dict[str, Any]] = Field(None, description="JSON schema for expected outputs")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Metadata including model_provider, temperature, etc.")
    is_production: bool = Field(False, description="Whether this version should be marked as production")

    @field_validator('version')
    @classmethod
    def validate_version(cls, v: str) -> str:
        """Basic semver validation."""
        parts = v.split('.')
        if len(parts) != 3:
            raise ValueError("Version must be in semver format (e.g., '1.0.0')")
        try:
            [int(p) for p in parts]
        except ValueError:
            raise ValueError("Version parts must be integers")
        return v


class PromptTemplateResponse(BaseModel):
    """Schema for prompt template response."""
    id: int
    slug: str
    version: str
    template_string: str
    input_variables: Optional[List[str]]
    output_schema: Optional[Dict[str, Any]]
    metadata: Optional[Dict[str, Any]] = None
    is_production: bool
    created_at: datetime
    updated_at: datetime

    @model_validator(mode='before')
    @classmethod
    def map_template_metadata(cls, data: Any) -> Any:
        """Map template_metadata from model to metadata in response."""
        if hasattr(data, '__dict__'):
            # SQLAlchemy model instance
            data_dict = {}
            for key, value in data.__dict__.items():
                if not key.startswith('_'):
                    if key == 'template_metadata':
                        data_dict['metadata'] = value
                    else:
                        data_dict[key] = value
            return data_dict
        elif isinstance(data, dict):
            # Already a dict
            if 'template_metadata' in data and 'metadata' not in data:
                data['metadata'] = data.pop('template_metadata', None)
        return data

    class Config:
        from_attributes = True


class GenerateRequest(BaseModel):
    """Schema for prompt generation request."""
    inputs: Dict[str, Any] = Field(..., description="Input variables to fill the template")


class GenerateResponse(BaseModel):
    """Schema for prompt generation response."""
    output: str
    prompt_template_id: int
    version: str
    metadata: Optional[Dict[str, Any]]


class OptimizationRequest(BaseModel):
    """Schema for optimization request."""
    golden_dataset: List[Dict[str, Any]] = Field(
        ...,
        description="Golden dataset with 'input' and 'expected_output' fields"
    )


class OptimizationResponse(BaseModel):
    """Schema for optimization response."""
    candidate_id: int
    candidate_version: str
    production_id: int
    production_version: str
    improvement_percentage: float
    rationale: str
    change_category: str  # logic, formatting, tone, or instruction
    evaluation_metrics: Dict[str, Any]
    ready_for_promotion: bool


class DiffResponse(BaseModel):
    """Schema for diff comparison response."""
    candidate: PromptTemplateResponse
    production: PromptTemplateResponse
    template_diff: str
    metrics_comparison: Dict[str, Any]
    rationale: Optional[str] = None


class ShadowModeComparisonResponse(BaseModel):
    """Schema for shadow mode comparison response."""
    id: int
    production_prompt_id: int
    candidate_prompt_id: int
    input_data: Dict[str, Any]
    production_output: str
    candidate_output: str
    production_latency: float
    candidate_latency: float
    user_feedback: Optional[str]
    comparison_metrics: Optional[Dict[str, Any]]
    is_evaluated: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ShadowModeStatisticsResponse(BaseModel):
    """Schema for shadow mode statistics response."""
    total_comparisons: int
    evaluated_count: int
    avg_production_latency: float
    avg_candidate_latency: float
    latency_improvement_percent: float
    production_faster: bool


class ShadowLogResponse(BaseModel):
    """Schema for shadow deployment log response."""
    id: int
    production_prompt_id: int
    candidate_prompt_id: Optional[int]
    input_data: Dict[str, Any]
    production_output: str
    candidate_output: Optional[str]
    production_latency: float
    candidate_latency: Optional[float]
    production_score: Optional[float]
    candidate_score: Optional[float]
    production_dimension_scores: Optional[Dict[str, float]]
    candidate_dimension_scores: Optional[Dict[str, float]]
    comparison_result: Optional[Dict[str, Any]]
    candidate_execution_successful: bool
    candidate_execution_error: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class ShadowDeploymentStatisticsResponse(BaseModel):
    """Schema for shadow deployment statistics response."""
    total_logs: int
    candidate_success_rate: float
    avg_production_score: float
    avg_candidate_score: float
    avg_improvement_percent: float
    candidate_wins: int
    production_wins: int
    candidate_win_rate: float

class PromoteRequest(BaseModel):
    """Schema for promoting a candidate to production."""
    rationale: Optional[str] = Field(None, description="Reason for promotion")
    run_regression_test: bool = Field(True, description="Run regression test before promotion")


class PromoteResponse(BaseModel):
    """Schema for promotion response."""
    success: bool
    previous_production_version: str
    new_production_version: str
    promotion_time: datetime
    rationale: Optional[str] = None
    promotion_audit_log_id: int


class RollbackRequest(BaseModel):
    """Schema for rolling back to a previous version."""
    rationale: str = Field(..., description="Reason for rollback")


class RollbackResponse(BaseModel):
    """Schema for rollback response."""
    success: bool
    rolled_back_from_version: str
    rolled_back_to_version: str
    rollback_time: datetime
    rationale: str
    promotion_audit_log_id: int


class CostEstimationResponse(BaseModel):
    """Schema for cost estimation response."""
    optimization_loop: Dict[str, Any]
    num_test_cases: int
    total_estimated_cost: float
    cost_per_test_case: float
    currency: str = "USD"


class CostSummaryResponse(BaseModel):
    """Schema for cost tracking summary."""
    total_cost_tracked: float
    cost_breakdown: Dict[str, float]
    currency: str = "USD"
