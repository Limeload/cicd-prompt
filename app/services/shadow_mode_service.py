"""
Shadow Mode Service - runs candidate prompts in the background during production calls.
Collects real-world comparison data without affecting user experience.
"""
import time
import asyncio
from typing import Dict, Any, Optional, List
from sqlalchemy.orm import Session
from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from app.models.prompt_template import PromptTemplate
from app.models.shadow_mode import ShadowModeComparison
from app.core.config import settings


class ShadowModeService:
    """
    Service for running shadow mode comparisons.
    
    Shadow mode allows testing candidate prompts against real production traffic
    without affecting the user experience. The production prompt response is
    returned immediately, while the candidate prompt runs in the background.
    """
    
    def __init__(self):
        """Initialize the shadow mode service."""
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY must be set in environment")
    
    async def execute_prompt_async(
        self,
        template_string: str,
        inputs: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None
    ) -> tuple[str, float]:
        """
        Execute a prompt template asynchronously and return output with latency.
        
        Args:
            template_string: The prompt template
            inputs: Input variables
            metadata: Optional metadata (model, temperature, etc.)
            
        Returns:
            Tuple of (output, latency_in_seconds)
        """
        try:
            llm = ChatOpenAI(
                model=metadata.get("model_provider", settings.GENERATION_MODEL) if metadata else settings.GENERATION_MODEL,
                temperature=metadata.get("temperature", 0.7) if metadata else 0.7,
                api_key=settings.OPENAI_API_KEY
            )
            
            prompt_template = ChatPromptTemplate.from_template(template_string)
            chain = prompt_template | llm
            
            start_time = time.time()
            response = await chain.ainvoke(inputs)
            latency = time.time() - start_time
            
            return response.content, latency
        except Exception as e:
            print(f"Error executing shadow mode prompt: {e}")
            return "", 0.0
    
    async def run_shadow_comparison(
        self,
        db: Session,
        production_prompt: PromptTemplate,
        candidate_prompt: PromptTemplate,
        inputs: Dict[str, Any],
        production_output: str,
        production_latency: float
    ) -> ShadowModeComparison:
        """
        Run candidate prompt in shadow mode and create comparison record.
        
        This runs asynchronously in the background and doesn't block the response.
        
        Args:
            db: Database session
            production_prompt: The production prompt template
            candidate_prompt: The candidate prompt template to test
            inputs: Input variables used
            production_output: Output from production prompt
            production_latency: Latency of production execution
            
        Returns:
            ShadowModeComparison record
        """
        # Execute candidate prompt
        candidate_output, candidate_latency = await self.execute_prompt_async(
            template_string=candidate_prompt.template_string,
            inputs=inputs,
            metadata=candidate_prompt.template_metadata
        )
        
        # Create comparison record
        comparison = ShadowModeComparison(
            production_prompt_id=production_prompt.id,
            candidate_prompt_id=candidate_prompt.id,
            input_data=inputs,
            production_output=production_output,
            candidate_output=candidate_output,
            production_latency=production_latency,
            candidate_latency=candidate_latency,
            is_evaluated=False
        )
        
        db.add(comparison)
        db.commit()
        db.refresh(comparison)
        
        return comparison
    
    
    def get_candidate_for_shadow_mode(
        self,
        db: Session,
        production_prompt: PromptTemplate
    ) -> Optional[PromptTemplate]:
        """
        Get the most recent candidate prompt for shadow mode testing.
        
        Args:
            db: Database session
            production_prompt: The production prompt template
            
        Returns:
            Most recent candidate prompt, or None if no candidates exist
        """
        # Get the most recent candidate (non-production) version of the same slug
        candidate = db.query(PromptTemplate).filter(
            PromptTemplate.slug == production_prompt.slug,
            PromptTemplate.is_production == False,
            PromptTemplate.id != production_prompt.id
        ).order_by(PromptTemplate.created_at.desc()).first()
        
        return candidate
    
    def get_shadow_comparisons(
        self,
        db: Session,
        production_prompt_id: Optional[int] = None,
        candidate_prompt_id: Optional[int] = None,
        limit: int = 100
    ) -> List[ShadowModeComparison]:
        """
        Get shadow mode comparison records.
        
        Args:
            db: Database session
            production_prompt_id: Filter by production prompt ID
            candidate_prompt_id: Filter by candidate prompt ID
            limit: Maximum number of records to return
            
        Returns:
            List of ShadowModeComparison records
        """
        query = db.query(ShadowModeComparison)
        
        if production_prompt_id:
            query = query.filter(ShadowModeComparison.production_prompt_id == production_prompt_id)
        
        if candidate_prompt_id:
            query = query.filter(ShadowModeComparison.candidate_prompt_id == candidate_prompt_id)
        
        return query.order_by(ShadowModeComparison.created_at.desc()).limit(limit).all()
    
    def get_shadow_statistics(
        self,
        db: Session,
        production_prompt_id: int,
        candidate_prompt_id: int
    ) -> Dict[str, Any]:
        """
        Get aggregated statistics for shadow mode comparisons.
        
        Args:
            db: Database session
            production_prompt_id: Production prompt ID
            candidate_prompt_id: Candidate prompt ID
            
        Returns:
            Dictionary with aggregated statistics
        """
        comparisons = db.query(ShadowModeComparison).filter(
            ShadowModeComparison.production_prompt_id == production_prompt_id,
            ShadowModeComparison.candidate_prompt_id == candidate_prompt_id
        ).all()
        
        if not comparisons:
            return {
                "total_comparisons": 0,
                "avg_production_latency": 0.0,
                "avg_candidate_latency": 0.0,
                "latency_improvement": 0.0
            }
        
        total = len(comparisons)
        avg_prod_latency = sum(c.production_latency for c in comparisons) / total
        avg_cand_latency = sum(c.candidate_latency for c in comparisons) / total
        latency_improvement = ((avg_prod_latency - avg_cand_latency) / avg_prod_latency * 100) if avg_prod_latency > 0 else 0.0
        
        evaluated_count = sum(1 for c in comparisons if c.is_evaluated)
        
        return {
            "total_comparisons": total,
            "evaluated_count": evaluated_count,
            "avg_production_latency": avg_prod_latency,
            "avg_candidate_latency": avg_cand_latency,
            "latency_improvement_percent": latency_improvement,
            "production_faster": avg_prod_latency < avg_cand_latency
        }

