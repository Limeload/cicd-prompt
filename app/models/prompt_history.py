"""
PromptHistory model - tracks lineage and parent relationships for optimization attempts.
"""
from sqlalchemy import Column, Integer, String, Text, JSON, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class PromptHistory(Base):
    """
    Prompt history model for tracking optimization lineage.
    
    Fields:
    - id: Primary key
    - prompt_template_id: Foreign key to PromptTemplate
    - parent_id: Foreign key to the parent PromptTemplate version (for lineage)
    - optimization_rationale: Text explaining why this version was created
    - evaluation_metrics: JSON object with format_pass_rate, accuracy_score, latency
    - created_at: Timestamp when this history entry was created
    """
    __tablename__ = "prompt_history"
    
    id = Column(Integer, primary_key=True, index=True)
    prompt_template_id = Column(Integer, ForeignKey("prompt_templates.id"), nullable=False, index=True)
    parent_id = Column(Integer, ForeignKey("prompt_templates.id"), nullable=True, index=True)
    
    # Optimization metadata
    optimization_rationale = Column(Text, nullable=True)  # AI-generated rationale for the change
    evaluation_metrics = Column(JSON, nullable=True)  # {format_pass_rate, accuracy_score, latency}
    
    # Timestamp
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    # Relationships
    prompt_template = relationship("PromptTemplate", foreign_keys=[prompt_template_id], back_populates="history_entries")
    parent = relationship("PromptTemplate", foreign_keys=[parent_id])
    
    def __repr__(self):
        return f"<PromptHistory(prompt_template_id={self.prompt_template_id}, parent_id={self.parent_id})>"

