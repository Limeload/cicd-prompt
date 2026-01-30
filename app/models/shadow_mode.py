"""
ShadowModeComparison model - tracks real-world comparisons between production and candidate prompts.
"""
from sqlalchemy import Column, Integer, String, Text, JSON, DateTime, ForeignKey, Float, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class ShadowModeComparison(Base):
    """
    Shadow mode comparison model for tracking real-world performance.
    
    Fields:
    - id: Primary key
    - production_prompt_id: Foreign key to production PromptTemplate
    - candidate_prompt_id: Foreign key to candidate PromptTemplate
    - input_data: JSON object with the input that was used
    - production_output: Output from production prompt
    - candidate_output: Output from candidate prompt
    - production_latency: Latency of production prompt execution (seconds)
    - candidate_latency: Latency of candidate prompt execution (seconds)
    - user_feedback: Optional user feedback on the production output (if collected)
    - comparison_metrics: JSON object with comparison scores (if evaluated)
    - created_at: Timestamp when this comparison was created
    """
    __tablename__ = "shadow_mode_comparisons"
    
    id = Column(Integer, primary_key=True, index=True)
    production_prompt_id = Column(Integer, ForeignKey("prompt_templates.id"), nullable=False, index=True)
    candidate_prompt_id = Column(Integer, ForeignKey("prompt_templates.id"), nullable=False, index=True)
    
    # Input and outputs
    input_data = Column(JSON, nullable=False)  # The input that was used
    production_output = Column(Text, nullable=False)
    candidate_output = Column(Text, nullable=False)
    
    # Performance metrics
    production_latency = Column(Float, nullable=False)  # Latency in seconds
    candidate_latency = Column(Float, nullable=False)  # Latency in seconds
    
    # Optional evaluation
    user_feedback = Column(Text, nullable=True)  # User feedback on production output
    comparison_metrics = Column(JSON, nullable=True)  # {similarity_score, quality_diff, etc.}
    
    # Metadata
    is_evaluated = Column(Boolean, default=False, nullable=False)  # Whether comparison was evaluated
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    
    # Relationships
    production_prompt = relationship("PromptTemplate", foreign_keys=[production_prompt_id])
    candidate_prompt = relationship("PromptTemplate", foreign_keys=[candidate_prompt_id])
    
    def __repr__(self):
        return f"<ShadowModeComparison(production_id={self.production_prompt_id}, candidate_id={self.candidate_prompt_id})>"

