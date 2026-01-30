"""
PromotionAuditLog model - tracks all promotion and rollback events for auditability.
Enables quick recovery and provides complete history of production deployments.
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class PromotionAuditLog(Base):
    """
    Audit log for prompt promotion and rollback events.

    Fields:
    - id: Primary key
    - prompt_slug: Slug of the prompt being promoted/rolled back
    - from_version: Version being replaced (for rollback)
    - to_version: Version being promoted
    - action: 'promote' or 'rollback'
    - promotion_criteria: JSON object with criteria used for promotion decision
    - performance_delta: JSON object comparing metrics before/after
    - promoted_by: User or system that initiated the action
    - rationale: Explanation for the promotion/rollback
    - rollback_available: Whether rollback is possible from this version
    - created_at: Timestamp of the action
    """
    __tablename__ = "promotion_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    prompt_slug = Column(String(255), nullable=False, index=True)
    from_version = Column(String(50), nullable=False)  # The version being replaced
    to_version = Column(String(50), nullable=False)    # The new production version
    action = Column(String(20), nullable=False)        # 'promote' or 'rollback'

    # Decision criteria and context
    promotion_criteria = Column(JSON, nullable=True)   # {improvement_threshold, format_pass_rate, regression_test, etc.}
    performance_delta = Column(JSON, nullable=True)    # {accuracy_delta, format_pass_rate_delta, latency_delta}

    # Metadata
    promoted_by = Column(String(255), nullable=True)   # User or 'system' for automated
    rationale = Column(Text, nullable=True)            # Explanation for action
    rollback_available = Column(String(50), nullable=True)  # Version to rollback to

    # Timestamp
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    def __repr__(self):
        return f"<PromotionAuditLog(slug={self.prompt_slug}, action={self.action}, from={self.from_version}, to={self.to_version})>"
