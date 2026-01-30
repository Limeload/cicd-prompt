"""
PromptTemplates model - core entity for versioned prompts.
Tracks prompt templates, versions, metadata, and production status.
"""
from sqlalchemy import Column, Integer, String, Text, JSON, DateTime, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class PromptTemplate(Base):
    """
    Prompt template model with versioning support.
    
    Fields:
    - id: Primary key
    - slug: Unique identifier (e.g., 'customer-support')
    - version: Semantic version (e.g., '1.0.0', '1.1.0')
    - template_string: The actual prompt template with placeholders
    - input_variables: JSON array of input variable names
    - output_schema: JSON schema for expected outputs
    - template_metadata: JSON object with model_provider, temperature, etc.
      Note: Using 'template_metadata' as column name because 'metadata' is reserved by SQLAlchemy.
      Access via .template_metadata or use the metadata property after instantiation.
    - is_production: Boolean flag indicating if this is the production version
    - created_at: Timestamp when this version was created
    - updated_at: Timestamp when this version was last updated
    """
    __tablename__ = "prompt_templates"
    
    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(255), nullable=False, index=True)
    version = Column(String(50), nullable=False)  # Semantic version (semver)
    
    # Prompt content
    template_string = Column(Text, nullable=False)
    input_variables = Column(JSON, nullable=True)  # Array of variable names
    output_schema = Column(JSON, nullable=True)  # JSON schema for outputs
    # Note: Using 'template_metadata' as column name because 'metadata' is reserved by SQLAlchemy
    template_metadata = Column(JSON, nullable=True)  # {model_provider, temperature, etc.}
    
    # Production flag
    is_production = Column(Boolean, default=False, nullable=False, index=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    history_entries = relationship("PromptHistory", back_populates="prompt_template", foreign_keys="PromptHistory.prompt_template_id")
    
    # Composite unique constraint: slug + version must be unique
    __table_args__ = (
        UniqueConstraint('slug', 'version', name='uq_prompt_slug_version'),
    )
    
    def __repr__(self):
        return f"<PromptTemplate(slug={self.slug}, version={self.version}, is_production={self.is_production})>"

