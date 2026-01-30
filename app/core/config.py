"""
Application configuration using Pydantic v2 settings.
"""
from pydantic_settings import BaseSettings
from pydantic import Field, model_validator
from typing import Optional


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""

    # Database
    DATABASE_URL: str = Field(default="sqlite:///./prompt_cicd.db", description="Database connection string")

    # LLM Provider Settings
    OPENAI_API_KEY: Optional[str] = Field(default=None, description="OpenAI API key")

    # Model settings - support both naming conventions
    JUDGE_MODEL: Optional[str] = Field(default=None, description="Judge LLM for blinded evaluation")
    GENERATION_MODEL: Optional[str] = Field(default=None, description="Model for prompt execution")

    # Alternative naming (for backward compatibility)
    EVALUATION_JUDGE_MODEL: Optional[str] = Field(default=None, description="Judge model (alternative name)")
    EVALUATION_INFERENCE_MODEL: Optional[str] = Field(default=None, description="Generation model (alternative name)")
    EVALUATION_TEMPERATURE: float = Field(default=0.0, description="Temperature for evaluation inference")

    # API Settings
    API_HOST: str = Field(default="0.0.0.0", description="API host")
    API_PORT: int = Field(default=8000, description="API port")
    API_RELOAD: bool = Field(default=True, description="Auto-reload on code changes")

    # Optimization Settings
    IMPROVEMENT_THRESHOLD: Optional[float] = Field(default=None, description="Minimum improvement percentage for promotion")
    MIN_FORMAT_PASS_RATE: float = Field(default=0.95, description="Minimum format pass rate required")

    # Alternative naming and additional settings
    DEFAULT_IMPROVEMENT_THRESHOLD: Optional[float] = Field(default=None, description="Improvement threshold (alternative name)")
    DEFAULT_REGRESSION_THRESHOLD: float = Field(default=0.02, description="Maximum regression percentage allowed")
    MAX_CANDIDATE_GENERATIONS: int = Field(default=3, description="Maximum candidate versions per improvement cycle")

    # Caching Settings
    ENABLE_CACHE: bool = Field(default=True, description="Enable LLM response caching")
    CACHE_TTL_SECONDS: int = Field(default=86400, description="Cache entry TTL in seconds (default 24 hours)")
    USE_REDIS_CACHE: bool = Field(default=False, description="Use Redis for distributed caching")
    REDIS_URL: str = Field(default="redis://localhost:6379", description="Redis connection URL")

    # Cost Estimation Settings
    ENABLE_COST_ESTIMATION: bool = Field(default=True, description="Enable cost estimation before optimization")
    COST_ESTIMATION_MODE: str = Field(default="estimate_only", description="'estimate_only' or 'estimate_and_limit'")
    MAX_OPTIMIZATION_COST: Optional[float] = Field(default=None, description="Maximum cost allowed per optimization run (USD)")
    TRACK_ACTUAL_COSTS: bool = Field(default=True, description="Track actual API costs used")

    @model_validator(mode='after')
    def map_alternative_fields(self):
        """Map alternative field names to primary names if primary is not set"""
        # Map judge model
        if not self.JUDGE_MODEL and self.EVALUATION_JUDGE_MODEL:
            self.JUDGE_MODEL = self.EVALUATION_JUDGE_MODEL
        if not self.JUDGE_MODEL:
            self.JUDGE_MODEL = "gpt-4o"

        # Map generation model
        if not self.GENERATION_MODEL and self.EVALUATION_INFERENCE_MODEL:
            self.GENERATION_MODEL = self.EVALUATION_INFERENCE_MODEL
        if not self.GENERATION_MODEL:
            self.GENERATION_MODEL = "gpt-4o-mini"

        # Map improvement threshold
        if self.IMPROVEMENT_THRESHOLD is None and self.DEFAULT_IMPROVEMENT_THRESHOLD is not None:
            self.IMPROVEMENT_THRESHOLD = self.DEFAULT_IMPROVEMENT_THRESHOLD
        if self.IMPROVEMENT_THRESHOLD is None:
            self.IMPROVEMENT_THRESHOLD = 0.10

        return self

    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"  # Ignore extra fields instead of raising errors


settings = Settings()

