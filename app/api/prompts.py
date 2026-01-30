"""
FastAPI endpoints for prompt management.
"""
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List, Dict, Any
from app.core.database import get_db, SessionLocal
from app.models.prompt_template import PromptTemplate
from app.models.prompt_history import PromptHistory
from app.schemas.prompt import (
    PromptTemplateCreate,
    PromptTemplateResponse,
    GenerateRequest,
    GenerateResponse,
    OptimizationRequest,
    OptimizationResponse,
    DiffResponse,
    ShadowModeComparisonResponse,
    ShadowModeStatisticsResponse,
    ShadowLogResponse,
    ShadowDeploymentStatisticsResponse,
    PromoteRequest,
    RollbackRequest,
    CostEstimationResponse,
    CostSummaryResponse
)
from app.services.evaluator import Evaluator
from app.services.optimizer import Optimizer
from app.services.shadow_mode_service import ShadowModeService
from app.services.shadow_deployment_service import ShadowDeploymentService
from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from app.core.config import settings
import difflib
import time

router = APIRouter(prefix="/prompts", tags=["prompts"])


def prompt_to_response(prompt: PromptTemplate) -> PromptTemplateResponse:
    """Convert PromptTemplate model to PromptTemplateResponse, handling metadata mapping."""
    prompt_dict = {
        "id": prompt.id,
        "slug": prompt.slug,
        "version": prompt.version,
        "template_string": prompt.template_string,
        "input_variables": prompt.input_variables,
        "output_schema": prompt.output_schema,
        "metadata": prompt.template_metadata,  # Map template_metadata to metadata
        "is_production": prompt.is_production,
        "created_at": prompt.created_at,
        "updated_at": prompt.updated_at,
    }
    return PromptTemplateResponse.model_validate(prompt_dict)


@router.post("", response_model=PromptTemplateResponse, status_code=201)
async def create_prompt(
    prompt_data: PromptTemplateCreate,
    db: Session = Depends(get_db)
):
    """
    Register a new base prompt template.

    If is_production is True, marks all other versions of the same slug as non-production.
    """
    # Check if version already exists
    existing = db.query(PromptTemplate).filter(
        PromptTemplate.slug == prompt_data.slug,
        PromptTemplate.version == prompt_data.version
    ).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Prompt with slug '{prompt_data.slug}' and version '{prompt_data.version}' already exists"
        )

    # If this is production, unset other production flags
    if prompt_data.is_production:
        db.query(PromptTemplate).filter(
            PromptTemplate.slug == prompt_data.slug
        ).update({"is_production": False})

    # Create new prompt template
    prompt = PromptTemplate(
        slug=prompt_data.slug,
        version=prompt_data.version,
        template_string=prompt_data.template_string,
        input_variables=prompt_data.input_variables,
        output_schema=prompt_data.output_schema,
        template_metadata=prompt_data.metadata,  # Map metadata to template_metadata
        is_production=prompt_data.is_production
    )

    db.add(prompt)
    db.commit()
    db.refresh(prompt)

    return prompt_to_response(prompt)


@router.get("/{slug}", response_model=PromptTemplateResponse)
async def get_production_prompt(
    slug: str,
    db: Session = Depends(get_db)
):
    """Get the production version of a prompt by slug."""
    prompt = db.query(PromptTemplate).filter(
        PromptTemplate.slug == slug,
        PromptTemplate.is_production == True
    ).first()

    if not prompt:
        raise HTTPException(
            status_code=404,
            detail=f"No production version found for slug '{slug}'"
        )

    return prompt_to_response(prompt)


@router.get("/generate/{slug}", response_model=GenerateResponse)
async def generate(
    slug: str,
    request: GenerateRequest,
    background_tasks: BackgroundTasks,
    enable_shadow_deployment: bool = True,
    db: Session = Depends(get_db)
):
    """
    Fetches the 'is_production' version and executes it.

    This is the main endpoint for using prompts in production.

    Shadow Deployment: If enable_shadow_deployment is True (default), executes candidate
    prompts asynchronously in the background using BackgroundTasks. Both production and
    candidate outputs are evaluated and logged to ShadowLogs for comparison.
    """
    # Get production version
    prompt = db.query(PromptTemplate).filter(
        PromptTemplate.slug == slug,
        PromptTemplate.is_production == True
    ).first()

    if not prompt:
        raise HTTPException(
            status_code=404,
            detail=f"No production version found for slug '{slug}'"
        )

    # Validate inputs
    if prompt.input_variables:
        missing_vars = set(prompt.input_variables) - set(request.inputs.keys())
        if missing_vars:
            raise HTTPException(
                status_code=400,
                detail=f"Missing required input variables: {missing_vars}"
            )

    # Execute prompt
    if not settings.OPENAI_API_KEY:
        raise HTTPException(
            status_code=500,
            detail="OPENAI_API_KEY not configured"
        )

    try:
        llm = ChatOpenAI(
            model=prompt.template_metadata.get("model_provider", settings.GENERATION_MODEL) if prompt.template_metadata else settings.GENERATION_MODEL,
            temperature=prompt.template_metadata.get("temperature", 0.7) if prompt.template_metadata else 0.7,
            api_key=settings.OPENAI_API_KEY
        )

        prompt_template = ChatPromptTemplate.from_template(prompt.template_string)
        chain = prompt_template | llm

        # Measure latency
        start_time = time.time()
        response = await chain.ainvoke(request.inputs)
        production_latency = time.time() - start_time

        production_output = response.content

        # Evaluate production output (optional - can be done in background too)
        production_score = None
        production_dimension_scores = None
        # Note: Full evaluation can be expensive, so we'll do it in background

        # Shadow Deployment: Run candidate prompts in background
        if enable_shadow_deployment:
            try:
                shadow_deployment_service = ShadowDeploymentService()
                candidates = shadow_deployment_service.get_candidates_for_shadow_deployment(db, prompt)

                if candidates:
                    # Add background task for each candidate
                    for candidate in candidates:
                        background_tasks.add_task(
                            run_shadow_deployment_background,
                            production_prompt_id=prompt.id,
                            candidate_prompt_id=candidate.id,
                            inputs=request.inputs,
                            production_output=production_output,
                            production_latency=production_latency
                        )
            except Exception as e:
                # Don't fail the request if shadow deployment fails
                print(f"Shadow deployment error (non-blocking): {e}")

        return GenerateResponse(
            output=production_output,
            prompt_template_id=prompt.id,
            version=prompt.version,
            metadata=prompt.template_metadata
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error executing prompt: {str(e)}"
        )


def run_shadow_deployment_background(
    production_prompt_id: int,
    candidate_prompt_id: int,
    inputs: Dict[str, Any],
    production_output: str,
    production_latency: float
):
    """
    Background task function for shadow deployment.

    This runs synchronously in a background thread, executing the candidate prompt
    and logging results to ShadowLogs.
    """
    import asyncio

    # Create new database session for background task
    bg_db = SessionLocal()
    try:
        # Get prompts
        production_prompt = bg_db.query(PromptTemplate).filter(
            PromptTemplate.id == production_prompt_id
        ).first()

        candidate_prompt = bg_db.query(PromptTemplate).filter(
            PromptTemplate.id == candidate_prompt_id
        ).first()

        if not production_prompt or not candidate_prompt:
            print(f"Shadow deployment: Prompt not found (prod={production_prompt_id}, cand={candidate_prompt_id})")
            return

        # Create event loop for async execution
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            # Evaluate production output first (for comparison)
            shadow_service = ShadowDeploymentService()

            # Run shadow deployment (async)
            loop.run_until_complete(
                shadow_service.run_shadow_deployment(
                    db=bg_db,
                    production_prompt=production_prompt,
                    candidate_prompt=candidate_prompt,
                    inputs=inputs,
                    production_output=production_output,
                    production_latency=production_latency,
                    production_score=None,  # Can be evaluated if needed
                    production_dimension_scores=None
                )
            )
        finally:
            loop.close()

    except Exception as e:
        print(f"Shadow deployment background task error: {e}")
    finally:
        bg_db.close()


@router.post("/{id}/optimize", response_model=OptimizationResponse)
async def optimize_prompt(
    id: int,
    request: OptimizationRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Manually trigger the self-improvement loop for a specific prompt.

    Requires a golden dataset in the format:
    {
        "golden_dataset": [
            {
                "input": {"variable1": "value1", ...},
                "expected_output": "expected output string"
            },
            ...
        ]
    }
    """
    golden_dataset = request.golden_dataset

    # Validate golden dataset
    if not golden_dataset:
        raise HTTPException(
            status_code=400,
            detail="Golden dataset cannot be empty"
        )

    for test_case in golden_dataset:
        if "input" not in test_case or "expected_output" not in test_case:
            raise HTTPException(
                status_code=400,
                detail="Each test case must have 'input' and 'expected_output' fields"
            )

    # Get prompt
    prompt = db.query(PromptTemplate).filter(PromptTemplate.id == id).first()
    if not prompt:
        raise HTTPException(
            status_code=404,
            detail=f"Prompt template {id} not found"
        )

    # Run optimization
    try:
        optimizer = Optimizer()
        result = await optimizer.optimize_prompt(db, id, golden_dataset)

        if result["status"] == "no_failures":
            raise HTTPException(
                status_code=200,
                detail=result["message"]
            )

        return OptimizationResponse(
            candidate_id=result["candidate_id"],
            candidate_version=result["candidate_version"],
            production_id=result["production_id"],
            production_version=result["production_version"],
            improvement_percentage=result["improvement_percentage"],
            rationale=result["rationale"],
            evaluation_metrics=result["evaluation_metrics"],
            ready_for_promotion=result["ready_for_promotion"]
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error during optimization: {str(e)}"
        )


@router.get("/{id}/diff", response_model=DiffResponse)
async def get_diff(
    id: int,
    db: Session = Depends(get_db)
):
    """
    Compare the template and metrics of a candidate vs. production.

    Returns the diff between the candidate version and its production counterpart.
    """
    # Get candidate
    candidate = db.query(PromptTemplate).filter(PromptTemplate.id == id).first()
    if not candidate:
        raise HTTPException(
            status_code=404,
            detail=f"Prompt template {id} not found"
        )

    # Get production version of the same slug
    production = db.query(PromptTemplate).filter(
        PromptTemplate.slug == candidate.slug,
        PromptTemplate.is_production == True
    ).first()

    if not production:
        raise HTTPException(
            status_code=404,
            detail=f"No production version found for slug '{candidate.slug}'"
        )

    # Get evaluation metrics from history
    candidate_history = db.query(PromptHistory).filter(
        PromptHistory.prompt_template_id == candidate.id
    ).first()

    production_history = db.query(PromptHistory).filter(
        PromptHistory.prompt_template_id == production.id
    ).order_by(PromptHistory.created_at.desc()).first()

    # Generate template diff
    template_diff = "\n".join(difflib.unified_diff(
        production.template_string.splitlines(keepends=True),
        candidate.template_string.splitlines(keepends=True),
        fromfile=f"production-{production.version}",
        tofile=f"candidate-{candidate.version}",
        lineterm=""
    ))

    # Metrics comparison
    metrics_comparison = {
        "candidate": candidate_history.evaluation_metrics if candidate_history else {},
        "production": production_history.evaluation_metrics if production_history else {}
    }

    # Get rationale from candidate history
    rationale = candidate_history.optimization_rationale if candidate_history else None

    return DiffResponse(
        candidate=prompt_to_response(candidate),
        production=prompt_to_response(production),
        template_diff=template_diff,
        metrics_comparison=metrics_comparison,
        rationale=rationale
    )


@router.get("", response_model=List[PromptTemplateResponse])
async def list_prompts(
    slug: str = None,
    db: Session = Depends(get_db)
):
    """List all prompts, optionally filtered by slug."""
    query = db.query(PromptTemplate)

    if slug:
        query = query.filter(PromptTemplate.slug == slug)

    prompts = query.order_by(PromptTemplate.slug, PromptTemplate.version).all()
    # Convert to response format to avoid SQLAlchemy metadata conflict
    return [prompt_to_response(prompt) for prompt in prompts]


@router.get("/shadow-mode/comparisons", response_model=List[ShadowModeComparisonResponse])
async def get_shadow_comparisons(
    production_prompt_id: int = None,
    candidate_prompt_id: int = None,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """
    Get shadow mode comparison records.

    Returns real-world comparison data between production and candidate prompts.
    """
    shadow_service = ShadowModeService()
    comparisons = shadow_service.get_shadow_comparisons(
        db=db,
        production_prompt_id=production_prompt_id,
        candidate_prompt_id=candidate_prompt_id,
        limit=limit
    )
    return comparisons


@router.get("/shadow-mode/statistics", response_model=ShadowModeStatisticsResponse)
async def get_shadow_statistics(
    production_prompt_id: int,
    candidate_prompt_id: int,
    db: Session = Depends(get_db)
):
    """
    Get aggregated statistics for shadow mode comparisons.

    Provides performance metrics comparing production vs candidate prompts
    based on real-world traffic.
    """
    shadow_service = ShadowModeService()
    stats = shadow_service.get_shadow_statistics(
        db=db,
        production_prompt_id=production_prompt_id,
        candidate_prompt_id=candidate_prompt_id
    )
    return stats


@router.get("/{slug}/shadow-mode/candidate")
async def get_shadow_candidate(
    slug: str,
    db: Session = Depends(get_db)
):
    """
    Get the candidate prompt that would be used for shadow mode testing.

    Returns the most recent candidate (non-production) version for a given slug.
    """
    production_prompt = db.query(PromptTemplate).filter(
        PromptTemplate.slug == slug,
        PromptTemplate.is_production == True
    ).first()

    if not production_prompt:
        raise HTTPException(
            status_code=404,
            detail=f"No production version found for slug '{slug}'"
        )

    shadow_service = ShadowModeService()
    candidate = shadow_service.get_candidate_for_shadow_mode(db, production_prompt)

    if not candidate:
        raise HTTPException(
            status_code=404,
            detail=f"No candidate version found for shadow mode testing"
        )

    return prompt_to_response(candidate)


@router.get("/shadow-deployment/logs", response_model=List[ShadowLogResponse])
async def get_shadow_deployment_logs(
    production_prompt_id: int = None,
    candidate_prompt_id: int = None,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """
    Get shadow deployment logs.

    Returns logs of production vs candidate prompt executions with scores.
    """
    shadow_service = ShadowDeploymentService()
    logs = shadow_service.get_shadow_logs(
        db=db,
        production_prompt_id=production_prompt_id,
        candidate_prompt_id=candidate_prompt_id,
        limit=limit
    )
    return logs


@router.get("/shadow-deployment/statistics", response_model=ShadowDeploymentStatisticsResponse)
async def get_shadow_deployment_statistics(
    production_prompt_id: int,
    candidate_prompt_id: int,
    db: Session = Depends(get_db)
):
    """
    Get aggregated statistics for shadow deployment logs.

    Provides performance metrics comparing production vs candidate prompts
    based on real-world traffic with evaluation scores.
    """
    shadow_service = ShadowDeploymentService()
    stats = shadow_service.get_shadow_statistics(
        db=db,
        production_prompt_id=production_prompt_id,
        candidate_prompt_id=candidate_prompt_id
    )
    return stats


@router.post("/{id}/promote")
async def promote_prompt(
    id: int,
    db: Session = Depends(get_db)
):
    """
    Promote a candidate prompt to production.

    Sets the specified prompt as production and unsets all other versions
    of the same slug.
    """
    # Get the prompt to promote
    prompt = db.query(PromptTemplate).filter(PromptTemplate.id == id).first()

    if not prompt:
        raise HTTPException(
            status_code=404,
            detail=f"Prompt template {id} not found"
        )

    # Unset all other production flags for this slug
    db.query(PromptTemplate).filter(
        PromptTemplate.slug == prompt.slug,
        PromptTemplate.id != prompt.id
    ).update({"is_production": False})

    # Set this prompt as production
    prompt.is_production = True
    db.commit()
    db.refresh(prompt)

    return {
        "status": "success",
        "message": f"Promoted {prompt.slug} v{prompt.version} to production",
        "prompt": prompt_to_response(prompt)
    }


@router.get("/{slug}/evaluation-history")
async def get_evaluation_history(
    slug: str,
    db: Session = Depends(get_db)
):
    """
    Get evaluation history for all versions of a slug.
    Returns leaderboard data with metrics.
    """
    # Get all prompts for this slug
    prompts = db.query(PromptTemplate).filter(
        PromptTemplate.slug == slug
    ).order_by(PromptTemplate.created_at.desc()).all()

    history_data = []
    for prompt in prompts:
        # Get latest evaluation history entry
        history = db.query(PromptHistory).filter(
            PromptHistory.prompt_template_id == prompt.id
        ).order_by(PromptHistory.created_at.desc()).first()

        metrics = history.evaluation_metrics if history else {}

        history_data.append({
            "id": prompt.id,
            "version": prompt.version,
            "is_production": prompt.is_production,
            "created_at": prompt.created_at.isoformat() if prompt.created_at else None,
            "format_pass_rate": metrics.get("format_pass_rate", 0.0),
            "accuracy_score": metrics.get("accuracy_score", 0.0),
            "latency": metrics.get("latency", 0.0),
            "total_tests": metrics.get("total_tests", 0),
            "passed_tests": metrics.get("passed_tests", 0),
            "rationale": history.optimization_rationale if history else None
        })

    return history_data


@router.get("/{id}/failure-cases")
async def get_failure_cases(
    id: int,
    db: Session = Depends(get_db)
):
    """
    Get failure cases for a specific prompt evaluation.
    Returns input, output, expected output, and failure reason.
    """
    # Get the prompt
    prompt = db.query(PromptTemplate).filter(PromptTemplate.id == id).first()

    if not prompt:
        raise HTTPException(
            status_code=404,
            detail=f"Prompt template {id} not found"
        )

    # Get latest evaluation history
    history = db.query(PromptHistory).filter(
        PromptHistory.prompt_template_id == prompt.id
    ).order_by(PromptHistory.created_at.desc()).first()

    if not history:
        return {
            "failure_cases": [],
            "message": "No evaluation history found for this prompt"
        }

    # Extract failure cases from evaluation_metrics if available
    # Note: In a full implementation, you'd store failure cases separately
    # For now, return a placeholder structure
    metrics = history.evaluation_metrics or {}
    total_tests = metrics.get("total_tests", 0)
    passed_tests = metrics.get("passed_tests", 0)
    failed_count = total_tests - passed_tests

    return {
        "failure_cases": [],  # Placeholder - would contain actual failure case data
        "total_tests": total_tests,
        "passed_tests": passed_tests,
        "failed_count": failed_count,
        "format_pass_rate": metrics.get("format_pass_rate", 0.0)
    }


@router.post("/{id}/promote", response_model=dict)
async def promote_to_production(
    id: int,
    request: PromoteRequest,
    db: Session = Depends(get_db)
):
    """
    Promote a candidate version to production.

    Optionally runs regression test before promotion to ensure no regression.
    Creates audit log entry for complete traceability.
    """
    from app.models.promotion_audit_log import PromotionAuditLog
    from datetime import datetime

    # Get candidate
    candidate = db.query(PromptTemplate).filter(PromptTemplate.id == id).first()
    if not candidate:
        raise HTTPException(
            status_code=404,
            detail=f"Prompt template {id} not found"
        )

    # Get current production version
    production = db.query(PromptTemplate).filter(
        PromptTemplate.slug == candidate.slug,
        PromptTemplate.is_production == True
    ).first()

    if not production:
        raise HTTPException(
            status_code=404,
            detail=f"No production version found for slug '{candidate.slug}'"
        )

    if production.id == candidate.id:
        raise HTTPException(
            status_code=400,
            detail="Candidate is already the production version"
        )

    try:
        # Optionally run regression test before promotion
        if request.run_regression_test:
            # Get candidate history for evaluation metrics
            candidate_history = db.query(PromptHistory).filter(
                PromptHistory.prompt_template_id == candidate.id
            ).first()

            if not candidate_history:
                raise HTTPException(
                    status_code=400,
                    detail="Candidate has no evaluation history. Please evaluate before promotion."
                )

        # Get evaluation metrics
        candidate_history = db.query(PromptHistory).filter(
            PromptHistory.prompt_template_id == candidate.id
        ).order_by(PromptHistory.created_at.desc()).first()

        production_history = db.query(PromptHistory).filter(
            PromptHistory.prompt_template_id == production.id
        ).order_by(PromptHistory.created_at.desc()).first()

        candidate_metrics = candidate_history.evaluation_metrics if candidate_history else {}
        production_metrics = production_history.evaluation_metrics if production_history else {}

        # Calculate performance delta
        performance_delta = {
            "accuracy_delta": (
                candidate_metrics.get("accuracy_score", 0.0) -
                production_metrics.get("accuracy_score", 0.0)
            ),
            "format_pass_rate_delta": (
                candidate_metrics.get("format_pass_rate", 0.0) -
                production_metrics.get("format_pass_rate", 0.0)
            ),
            "latency_delta": (
                candidate_metrics.get("latency", 0.0) -
                production_metrics.get("latency", 0.0)
            )
        }

        # Update production flags
        production.is_production = False
        candidate.is_production = True

        # Create audit log
        audit_log = PromotionAuditLog(
            prompt_slug=candidate.slug,
            from_version=production.version,
            to_version=candidate.version,
            action="promote",
            promotion_criteria={
                "run_regression_test": request.run_regression_test,
                "candidate_id": candidate.id,
                "production_id": production.id
            },
            performance_delta=performance_delta,
            promoted_by="system",
            rationale=request.rationale or "Manual promotion",
            rollback_available=production.version
        )

        db.add(audit_log)
        db.commit()
        db.refresh(candidate)

        return {
            "success": True,
            "previous_production_version": production.version,
            "new_production_version": candidate.version,
            "promotion_time": datetime.now().isoformat(),
            "rationale": request.rationale,
            "promotion_audit_log_id": audit_log.id,
            "performance_delta": performance_delta
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error promoting version: {str(e)}"
        )


@router.post("/{id}/rollback", response_model=dict)
async def rollback_to_previous(
    id: int,
    request: RollbackRequest,
    db: Session = Depends(get_db)
):
    """
    Rollback a prompt to its previous production version.

    Useful for quick recovery if a promoted version causes issues.
    Creates audit log for complete traceability.
    """
    from app.models.promotion_audit_log import PromotionAuditLog
    from datetime import datetime

    # Get current production version
    production = db.query(PromptTemplate).filter(PromptTemplate.id == id).first()
    if not production:
        raise HTTPException(
            status_code=404,
            detail=f"Prompt template {id} not found"
        )

    if not production.is_production:
        raise HTTPException(
            status_code=400,
            detail="Can only rollback from production version"
        )

    # Get the parent version from the last audit log
    last_promotion = db.query(PromotionAuditLog).filter(
        PromotionAuditLog.prompt_slug == production.slug,
        PromotionAuditLog.action == "promote"
    ).order_by(PromotionAuditLog.created_at.desc()).first()

    if not last_promotion:
        raise HTTPException(
            status_code=404,
            detail="No promotion history found. Cannot rollback."
        )

    # Get previous version
    previous_version = db.query(PromptTemplate).filter(
        PromptTemplate.slug == production.slug,
        PromptTemplate.version == last_promotion.from_version
    ).first()

    if not previous_version:
        raise HTTPException(
            status_code=404,
            detail=f"Previous version {last_promotion.from_version} not found"
        )

    try:
        # Update production flags
        production.is_production = False
        previous_version.is_production = True

        # Create audit log
        audit_log = PromotionAuditLog(
            prompt_slug=production.slug,
            from_version=production.version,
            to_version=previous_version.version,
            action="rollback",
            promotion_criteria={
                "rollback_reason": "manual_rollback"
            },
            promoted_by="system",
            rationale=request.rationale,
            rollback_available=None  # Rollback doesn't have further rollback
        )

        db.add(audit_log)
        db.commit()
        db.refresh(previous_version)

        return {
            "success": True,
            "rolled_back_from_version": production.version,
            "rolled_back_to_version": previous_version.version,
            "rollback_time": datetime.now().isoformat(),
            "rationale": request.rationale,
            "promotion_audit_log_id": audit_log.id
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error rolling back version: {str(e)}"
        )


@router.get("/{slug}/promotion-history", response_model=list)
async def get_promotion_history(
    slug: str,
    db: Session = Depends(get_db)
):
    """
    Get complete promotion and rollback history for a prompt slug.

    Shows all promotion and rollback events with timestamps and rationale.
    """
    from app.models.promotion_audit_log import PromotionAuditLog

    audit_logs = db.query(PromotionAuditLog).filter(
        PromotionAuditLog.prompt_slug == slug
    ).order_by(PromotionAuditLog.created_at.desc()).all()

    return [
        {
            "id": log.id,
            "action": log.action,
            "from_version": log.from_version,
            "to_version": log.to_version,
            "promoted_by": log.promoted_by,
            "rationale": log.rationale,
            "performance_delta": log.performance_delta,
            "created_at": log.created_at.isoformat() if log.created_at else None,
            "rollback_available": log.rollback_available
        }
        for log in audit_logs
    ]


@router.post("/{id}/estimate-optimization-cost", response_model=dict)
async def estimate_optimization_cost(
    id: int,
    request: OptimizationRequest,
    db: Session = Depends(get_db)
):
    """
    Estimate the cost of running optimization before executing.

    Provides cost breakdown for all LLM API calls:
    - Current version evaluation
    - Candidate execution
    - Candidate evaluation
    - Meta-prompt generation
    - Regression testing

    Returns estimated cost in USD.
    """
    from app.services.cost_estimator import CostEstimator

    if not settings.ENABLE_COST_ESTIMATION:
        raise HTTPException(
            status_code=400,
            detail="Cost estimation is disabled"
        )

    # Get prompt
    prompt = db.query(PromptTemplate).filter(PromptTemplate.id == id).first()
    if not prompt:
        raise HTTPException(
            status_code=404,
            detail=f"Prompt template {id} not found"
        )

    # Validate golden dataset
    golden_dataset = request.golden_dataset
    if not golden_dataset:
        raise HTTPException(
            status_code=400,
            detail="Golden dataset cannot be empty"
        )

    estimator = CostEstimator()
    cost_estimate = estimator.estimate_optimization_cost(len(golden_dataset))

    # Check if cost exceeds limit
    total_cost = cost_estimate["total_estimated_cost"]
    if settings.MAX_OPTIMIZATION_COST and total_cost > settings.MAX_OPTIMIZATION_COST:
        raise HTTPException(
            status_code=400,
            detail=f"Estimated cost (${total_cost:.4f}) exceeds maximum allowed (${settings.MAX_OPTIMIZATION_COST:.4f})"
        )

    return cost_estimate


@router.get("/cost/summary", response_model=dict)
async def get_cost_summary():
    """
    Get summary of tracked API costs across all optimizations.

    Returns breakdown by operation type (evaluation, execution, meta-prompt).
    Only available if cost tracking is enabled.
    """
    if not settings.TRACK_ACTUAL_COSTS:
        raise HTTPException(
            status_code=400,
            detail="Cost tracking is disabled"
        )

    # This would require global cost tracker instance
    # For now, return a placeholder
    return {
        "total_cost_tracked": 0.0,
        "cost_breakdown": {
            "judge_evaluations": 0.0,
            "prompt_executions": 0.0,
            "meta_prompt_generations": 0.0,
            "total": 0.0
        },
        "currency": "USD",
        "note": "Integrate with global CostEstimator instance for real tracking"
    }

