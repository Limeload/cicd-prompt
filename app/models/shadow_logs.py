"""
ShadowLogs model - tracks shadow deployment execution logs with scores.
Records both production and candidate prompt executions for real-world comparison.
"""
from sqlalchemy import Column, Integer, String, Text, JSON, DateTime, ForeignKey, Float, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class ShadowLog(Base):
    """
    Shadow deployment log model for tracking production vs candidate performance.
    
    Fields:
    - id: Primary key
    - production_prompt_id: Foreign key to production PromptTemplate
    - candidate_prompt_id: Foreign key to candidate PromptTemplate (nullable if no candidate)
    - input_data: JSON object with the input that was used
    - production_output: Output from production prompt
    - candidate_output: Output from candidate prompt (nullable)
    - production_latency: Latency of production prompt execution (seconds)
    - candidate_latency: Latency of candidate prompt execution (seconds, nullable)
    - production_score: Evaluation score for production output (0-1)
    - candidate_score: Evaluation score for candidate output (0-1, nullable)
    - production_dimension_scores: JSON with dimension scores for production
    - candidate_dimension_scores: JSON with dimension scores for candidate
    - comparison_result: JSON with comparison metrics (winner, score_diff, etc.)
    - created_at: Timestamp when this log was created
    """
    __tablename__ = "shadow_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    production_prompt_id = Column(Integer, ForeignKey("prompt_templates.id"), nullable=False, index=True)
    candidate_prompt_id = Column(Integer, ForeignKey("prompt_templates.id"), nullable=True, index=True)
    
    # Input and outputs
    input_data = Column(JSON, nullable=False)  # The input that was used
    production_output = Column(Text, nullable=False)
    candidate_output = Column(Text, nullable=True)  # May be null if candidate execution failed
    
    # Performance metrics
    production_latency = Column(Float, nullable=False)  # Latency in seconds
    candidate_latency = Column(Float, nullable=True)  # Latency in seconds (nullable)
    
    # Evaluation scores
    production_score = Column(Float, nullable=True)  # Overall score (0-1)
    candidate_score = Column(Float, nullable=True)  # Overall score (0-1)
    production_dimension_scores = Column(JSON, nullable=True)  # {correctness, relevance, etc.}
    candidate_dimension_scores = Column(JSON, nullable=True)  # {correctness, relevance, etc.}
    
    # Comparison results
    comparison_result = Column(JSON, nullable=True)  # {winner, score_diff, improvement_percent, etc.}
    
    # Metadata
    candidate_execution_successful = Column(Boolean, default=False, nullable=False)
    candidate_execution_error = Column(Text, nullable=True)  # Error message if candidate failed
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    
    # Relationships
    production_prompt = relationship("PromptTemplate", foreign_keys=[production_prompt_id])
    candidate_prompt = relationship("PromptTemplate", foreign_keys=[candidate_prompt_id])
    
    def __repr__(self):
        return f"<ShadowLog(production_id={self.production_prompt_id}, candidate_id={self.candidate_prompt_id}, production_score={self.production_score})>"

