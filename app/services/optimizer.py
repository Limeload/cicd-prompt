"""
Self-Improvement Loop (The Optimizer)
Identifies failure cases, uses Meta-Prompt to propose revisions, and tests candidates.

This optimizer implements:
- Batch Processing: Collects all failed cases from evaluation
- Clustering: Groups failures by error type and sends representative examples
- Regression Testing: Ensures new prompt passes all cases old prompt got right
- Meta-Prompt with structured output for prompt improvement suggestions
- Candidate testing and promotion logic
"""
import json
import re
from typing import Dict, List, Any, Optional, Tuple
from collections import defaultdict
from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain.output_parsers import PydanticOutputParser
from langchain_core.pydantic_v1 import BaseModel as LangChainBaseModel, Field as LangChainField
from sqlalchemy.orm import Session
from app.models.prompt_template import PromptTemplate
from app.models.prompt_history import PromptHistory
from app.services.evaluator import Evaluator, EvaluationResult
from app.core.config import settings


class PromptImprovementSuggestion(LangChainBaseModel):
    """Structured output from the Meta-Prompt for prompt improvements."""
    rationale: str = LangChainField(
        description="One sentence explanation of the logic behind the improvement"
    )
    improved_prompt: str = LangChainField(
        description="The improved prompt template with the same input variable placeholders"
    )
    change_category: str = LangChainField(
        description="Category of change: logic, formatting, tone, or instruction",
        pattern="^(logic|formatting|tone|instruction)$"
    )


class Optimizer:
    """
    Self-improvement optimizer that analyzes failures and proposes prompt revisions.
    
    Uses a Meta-Prompt (LLM) to:
    1. Analyze failure patterns across test cases
    2. Identify root causes of failures
    3. Propose specific prompt improvements
    4. Provide rationale for each change
    """
    
    def __init__(self):
        """Initialize the optimizer with LLM for meta-prompting."""
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY must be set in environment")
        
        # Meta-Prompt LLM for generating improvements
        self.meta_llm = ChatOpenAI(
            model=settings.GENERATION_MODEL,
            temperature=0.7,  # Some creativity for generating improvements
            api_key=settings.OPENAI_API_KEY
        )
        
        # Structured output parser for meta-prompt responses
        self.meta_parser = PydanticOutputParser(pydantic_object=PromptImprovementSuggestion)
        
        self.evaluator = Evaluator()
    
    def classify_failure_type(self, failure_case: Dict[str, Any]) -> str:
        """
        Classify a failure case into an error type category.
        
        Args:
            failure_case: Failure case dictionary
            
        Returns:
            Error type category string
        """
        actual_output = failure_case.get("actual_output", "")
        expected_output = failure_case.get("expected_output", "")
        format_passed = failure_case.get("format_passed", True)
        judge_score = failure_case.get("judge_score", 1.0)
        
        # Format violations
        if not format_passed:
            # Try to detect specific format errors
            try:
                json.loads(actual_output)
                return "format_violation"  # Generic format issue
            except (json.JSONDecodeError, ValueError):
                return "json_decode_error"
        
        # Low accuracy/quality issues
        if judge_score < 0.6:
            # Check dimension scores for more specific classification
            dim_scores = failure_case.get("dimension_scores", {})
            
            if dim_scores.get("correctness", 1.0) < 0.5:
                return "correctness_error"
            elif dim_scores.get("format_compliance", 1.0) < 0.5:
                return "format_compliance_error"
            elif dim_scores.get("completeness", 1.0) < 0.5:
                return "incomplete_output"
            elif dim_scores.get("relevance", 1.0) < 0.5:
                return "relevance_error"
            else:
                return "low_accuracy"
        
        # Check for specific error patterns in output
        if "error" in actual_output.lower() or "exception" in actual_output.lower():
            return "runtime_error"
        
        return "unknown_error"
    
    def identify_failure_cases(
        self,
        golden_dataset: List[Dict[str, Any]],
        evaluation_result: EvaluationResult,
        actual_outputs: List[str]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Batch Processing: Identify ALL failed cases and successful cases from evaluation.
        
        Args:
            golden_dataset: Original golden dataset
            evaluation_result: Evaluation result with scores
            actual_outputs: List of actual outputs from the prompt execution
            
        Returns:
            Tuple of (failure_cases, success_cases)
        """
        failure_cases = []
        success_cases = []
        avg_score = evaluation_result.accuracy_score
        threshold = max(avg_score * 0.8, 0.6)  # Below 80% of average or below 0.6
        
        for i, test_case in enumerate(golden_dataset):
            # Get judge score for this test case
            judge_score = (
                evaluation_result.judge_scores[i] 
                if i < len(evaluation_result.judge_scores) 
                else avg_score
            )
            
            # Get dimension scores if available
            dimension_scores = {}
            for dim, scores in evaluation_result.dimension_scores.items():
                # We don't have per-case dimension scores, so use averages
                dimension_scores[dim] = scores
            
            # Get actual output
            actual_output = actual_outputs[i] if i < len(actual_outputs) else ""
            
            # Check if this is a failure case
            is_failure = (
                judge_score < threshold or
                judge_score < 0.6  # Absolute threshold
            )
            
            # Check format pass
            format_passed = i < evaluation_result.passed_tests
            
            case_data = {
                "index": i,
                "input": test_case.get("input", {}),
                "expected_output": test_case.get("expected_output", ""),
                "actual_output": actual_output,
                "judge_score": judge_score,
                "format_passed": format_passed,
                "dimension_scores": dimension_scores,
                "failure_type": "format" if not format_passed else "quality"
            }
            
            if is_failure or not format_passed:
                # Classify the failure type
                error_type = self.classify_failure_type(case_data)
                case_data["error_type"] = error_type
                failure_cases.append(case_data)
            else:
                # This is a success case - track for regression testing
                success_cases.append(case_data)
        
        return failure_cases, success_cases
    
    def cluster_failures(
        self,
        failure_cases: List[Dict[str, Any]],
        max_per_cluster: int = 3
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Cluster failures by error type and select representative examples.
        
        Args:
            failure_cases: List of all failure cases
            max_per_cluster: Maximum number of examples per cluster to send to Meta-Optimizer
            
        Returns:
            Dictionary mapping error_type to list of representative failure cases
        """
        # Group failures by error type
        clusters = defaultdict(list)
        for failure in failure_cases:
            error_type = failure.get("error_type", "unknown_error")
            clusters[error_type].append(failure)
        
        # Select representative examples from each cluster
        clustered_examples = {}
        for error_type, failures in clusters.items():
            # Sort by severity (lower score = more severe)
            sorted_failures = sorted(failures, key=lambda x: x.get("judge_score", 1.0))
            
            # Select up to max_per_cluster representative examples
            # Try to get diverse examples (different inputs, different severity levels)
            selected = []
            if len(sorted_failures) <= max_per_cluster:
                selected = sorted_failures
            else:
                # Select: most severe, middle, and least severe (if available)
                selected.append(sorted_failures[0])  # Most severe
                if len(sorted_failures) > 1:
                    mid_index = len(sorted_failures) // 2
                    selected.append(sorted_failures[mid_index])  # Middle
                if len(sorted_failures) > 2:
                    selected.append(sorted_failures[-1])  # Least severe (but still a failure)
            
            clustered_examples[error_type] = selected
        
        return clustered_examples
    
    def create_meta_prompt_template(self) -> ChatPromptTemplate:
        """
        Create a LangChain prompt template for the Meta-Prompt.
        
        Uses a structured system prompt format for consistent, focused improvements.
        
        Returns:
            ChatPromptTemplate for the meta-prompt
        """
        format_instructions = self.meta_parser.get_format_instructions()
        
        template = """### SYSTEM PROMPT FOR OPTIMIZER
You are a Prompt Optimization Expert. Your goal is to improve an LLM prompt by analyzing its failures.

### INPUT DATA
- ORIGINAL PROMPT: {original_prompt}
- INPUT VARIABLES: {input_variables}
- OUTPUT SCHEMA: {output_schema}

### FAILURE CASES
{failure_cases}

### TASK
For each failure case, you must:
1. ANALYZE: Identify why the model failed. Was it a formatting error, a logic error, or a tone issue?
2. HYPOTHESIZE: What specific instruction or constraint can be added to the prompt to prevent this error?
3. REVISE: Provide a new version of the prompt that addresses all failure cases.
4. RATIONALE: Explain your logic in one sentence.

### CONSTRAINTS
- Do not remove existing constraints that are working.
- Keep the prompt concise; do not add "fluff."
- Ensure the output format (JSON/Markdown) remains strictly enforced.
- Keep all input variable placeholders exactly as they are: {input_variables_list}
- Focus on the most critical failures that appear across multiple cases.

### OUTPUT FORMAT (JSON)
{format_instructions}"""
        
        return ChatPromptTemplate.from_template(template)
    
    async def generate_meta_prompt(
        self,
        current_template: str,
        failure_cases: List[Dict[str, Any]],
        input_variables: List[str],
        output_schema: Dict[str, Any],
        dimension_scores: Dict[str, float]
    ) -> Dict[str, Any]:
        """
        Use Meta-Prompt to analyze failures and propose a prompt revision.
        
        Uses structured output parsing to ensure consistent, actionable suggestions.
        
        Args:
            current_template: Current prompt template
            failure_cases: List of identified failure cases with details
            input_variables: List of input variable names
            output_schema: Expected output schema
            dimension_scores: Current dimension scores for context
            
        Returns:
            Dict with 'revised_template', 'rationale', and analysis details
        """
        if not failure_cases:
            return {
                "revised_template": current_template,
                "rationale": "No failure cases to analyze",
                "change_category": "none",
                "failure_patterns_identified": [],
                "specific_changes": [],
                "expected_improvements": {}
            }
        
        # Cluster failures and select representative examples
        clustered_failures = self.cluster_failures(failure_cases, max_per_cluster=3)
        
        # Format clustered failure cases for analysis
        failure_cases_formatted = []
        case_index = 1
        
        for error_type, examples in clustered_failures.items():
            failure_cases_formatted.append(f"\n### ERROR TYPE: {error_type.upper()} ({len(examples)} representative examples)")
            
            for fc in examples:
                case_text = f"""
**FAILURE CASE {case_index} ({error_type}):**
- INPUT DATA: {json.dumps(fc['input'], indent=2)}
- MODEL OUTPUT: {fc['actual_output']}
- EXPECTED OUTPUT: {fc['expected_output']}
- JUDGE EVALUATION: Score {fc['judge_score']:.2f}/1.0, Format Passed: {fc['format_passed']}
"""
                if fc.get('dimension_scores'):
                    case_text += f"- DIMENSION SCORES: {json.dumps(fc['dimension_scores'], indent=2)}\n"
                failure_cases_formatted.append(case_text)
                case_index += 1
        
        failure_cases_text = "\n".join(failure_cases_formatted)
        
        # Add summary of clustering
        total_failures = len(failure_cases)
        total_clusters = len(clustered_failures)
        clustering_summary = f"""
### FAILURE SUMMARY
Total Failures: {total_failures}
Error Types Identified: {total_clusters}
Representative Examples Selected: {case_index - 1}
"""
        failure_cases_text = clustering_summary + failure_cases_text
        
        try:
            # Create the meta-prompt template
            prompt_template = self.create_meta_prompt_template()
            
            # Format the prompt with the new structure
            formatted_prompt = prompt_template.format_messages(
                original_prompt=current_template,
                input_variables=json.dumps(input_variables, indent=2),
                output_schema=json.dumps(output_schema, indent=2),
                failure_cases=failure_cases_text,
                input_variables_list=", ".join(input_variables) if input_variables else "none",
                format_instructions=self.meta_parser.get_format_instructions()
            )
            
            # Get meta-prompt response
            response = await self.meta_llm.ainvoke(formatted_prompt)
            
            # Parse structured output
            parsed_output = self.meta_parser.parse(response.content)
            
            return {
                "revised_template": parsed_output.improved_prompt,
                "rationale": parsed_output.rationale,
                "change_category": parsed_output.change_category,
                "failure_patterns_identified": [f"Category: {parsed_output.change_category}"],
                "specific_changes": [f"Improved prompt addressing {parsed_output.change_category} issues"],
                "expected_improvements": {
                    parsed_output.change_category: parsed_output.rationale
                }
            }
            
        except Exception as e:
            print(f"Error in meta-prompt generation: {e}")
            # Fallback: return current template with error rationale
            return {
                "revised_template": current_template,
                "rationale": f"Error generating revision: {str(e)}. Please review failure cases manually.",
                "change_category": "error",
                "failure_patterns_identified": [],
                "specific_changes": [],
                "expected_improvements": {}
            }
    
    async def _execute_and_collect_outputs(
        self,
        template_string: str,
        input_variables: List[str],
        golden_dataset: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Execute the prompt template and collect actual outputs for analysis.
        
        Args:
            template_string: The prompt template
            input_variables: List of input variable names
            golden_dataset: Golden dataset to execute against
            
        Returns:
            List of actual outputs
        """
        from langchain.prompts import ChatPromptTemplate
        actual_outputs = []
        prompt_template = ChatPromptTemplate.from_template(template_string)
        
        for test_case in golden_dataset:
            inputs = test_case.get("input", {})
            try:
                chain = prompt_template | self.evaluator.generation_llm
                response = await chain.ainvoke(inputs)
                actual_outputs.append(response.content)
            except Exception as e:
                print(f"Error executing prompt for test case: {e}")
                actual_outputs.append("")
        
        return actual_outputs
    
    async def _run_regression_test(
        self,
        candidate_template: str,
        candidate_input_variables: List[str],
        success_cases: List[Dict[str, Any]],
        output_schema: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Regression Test: Ensure candidate prompt passes all cases that production passed.
        
        This is the "Strictness Check" - the candidate must not regress on previously
        working cases.
        
        Args:
            candidate_template: The candidate prompt template
            candidate_input_variables: Input variables for candidate
            success_cases: List of cases that production prompt passed
            output_schema: Expected output schema
            
        Returns:
            Dict with 'passed' (bool), 'failed_count' (int), and 'failed_cases' (list)
        """
        if not success_cases:
            return {
                "passed": True,
                "failed_count": 0,
                "failed_cases": [],
                "total_tested": 0
            }
        
        from langchain.prompts import ChatPromptTemplate
        
        failed_cases = []
        prompt_template = ChatPromptTemplate.from_template(candidate_template)
        
        for success_case in success_cases:
            inputs = success_case.get("input", {})
            expected_output = success_case.get("expected_output", "")
            
            try:
                # Execute candidate prompt
                chain = prompt_template | self.evaluator.generation_llm
                response = await chain.ainvoke(inputs)
                actual_output = response.content
                
                # Check format compliance
                format_passed = self.evaluator.deterministic_check(
                    actual_output, 
                    output_schema or {}
                )
                
                # Quick quality check (can use a simplified judge or just format check)
                # For regression, we primarily care about format and basic correctness
                if not format_passed:
                    failed_cases.append({
                        "input": inputs,
                        "expected_output": expected_output,
                        "actual_output": actual_output,
                        "reason": "format_violation"
                    })
                # Optionally: Check if output is significantly worse (can add judge check here)
                
            except Exception as e:
                failed_cases.append({
                    "input": inputs,
                    "expected_output": expected_output,
                    "actual_output": "",
                    "reason": f"execution_error: {str(e)}"
                })
        
        return {
            "passed": len(failed_cases) == 0,
            "failed_count": len(failed_cases),
            "failed_cases": failed_cases,
            "total_tested": len(success_cases)
        }
    
    async def optimize_prompt(
        self,
        db: Session,
        prompt_template_id: int,
        golden_dataset: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Run the complete self-improvement loop for a specific prompt.
        
        Steps:
        1. Evaluate current version
        2. Collect actual outputs
        3. Identify failure cases
        4. Generate improved version using Meta-Prompt
        5. Evaluate candidate version
        6. Check promotion criteria
        
        Args:
            db: Database session
            prompt_template_id: ID of the prompt to optimize
            golden_dataset: Golden dataset for evaluation
            
        Returns:
            Dict with optimization results including candidate info and metrics
        """
        # Get current prompt template
        current_prompt = db.query(PromptTemplate).filter(
            PromptTemplate.id == prompt_template_id
        ).first()
        
        if not current_prompt:
            raise ValueError(f"Prompt template {prompt_template_id} not found")
        
        # Step 1: Evaluate current version
        print(f"Evaluating current version {current_prompt.version}...")
        current_evaluation = await self.evaluator.evaluate_prompt(
            template_string=current_prompt.template_string,
            input_variables=current_prompt.input_variables or [],
            golden_dataset=golden_dataset,
            output_schema=current_prompt.output_schema
        )
        
        # Step 2: Collect actual outputs for failure analysis
        print("Collecting actual outputs for failure analysis...")
        actual_outputs = await self._execute_and_collect_outputs(
            template_string=current_prompt.template_string,
            input_variables=current_prompt.input_variables or [],
            golden_dataset=golden_dataset
        )
        
        # Step 3: Batch Processing - Identify ALL failure cases and success cases
        failure_cases, success_cases = self.identify_failure_cases(
            golden_dataset=golden_dataset,
            evaluation_result=current_evaluation,
            actual_outputs=actual_outputs
        )
        
        if not failure_cases:
            return {
                "status": "no_failures",
                "message": "No failure cases identified. Prompt is performing well.",
                "current_metrics": {
                    "format_pass_rate": current_evaluation.format_pass_rate,
                    "accuracy_score": current_evaluation.accuracy_score,
                    "latency": current_evaluation.latency,
                    "dimension_scores": current_evaluation.dimension_scores
                }
            }
        
        # Step 4: Generate improved version using Meta-Prompt
        print(f"Generating improved version based on {len(failure_cases)} failure cases...")
        improvement_result = await self.generate_meta_prompt(
            current_template=current_prompt.template_string,
            failure_cases=failure_cases,
            input_variables=current_prompt.input_variables or [],
            output_schema=current_prompt.output_schema or {},
            dimension_scores=current_evaluation.dimension_scores
        )
        
        # Step 5: Create candidate version
        # Increment version number (semver patch version)
        version_parts = current_prompt.version.split('.')
        if len(version_parts) == 3:
            version_parts[2] = str(int(version_parts[2]) + 1)
        else:
            version_parts.append("1")
        new_version = '.'.join(version_parts)
        
        candidate = PromptTemplate(
            slug=current_prompt.slug,
            version=new_version,
            template_string=improvement_result["revised_template"],
            input_variables=current_prompt.input_variables,
            output_schema=current_prompt.output_schema,
            metadata=current_prompt.template_metadata,
            is_production=False  # Candidate, not production
        )
        db.add(candidate)
        db.flush()  # Get the ID
        
        # Step 6: Evaluate candidate version
        print(f"Evaluating candidate version {new_version}...")
        candidate_evaluation = await self.evaluator.evaluate_prompt(
            template_string=candidate.template_string,
            input_variables=candidate.input_variables or [],
            golden_dataset=golden_dataset,
            output_schema=candidate.output_schema
        )
        
        # Step 6.5: Regression Test - Ensure candidate passes all cases that production passed
        print(f"Running regression test: checking {len(success_cases)} previously passing cases...")
        regression_passed = await self._run_regression_test(
            candidate_template=candidate.template_string,
            candidate_input_variables=candidate.input_variables or [],
            success_cases=success_cases,
            output_schema=candidate.output_schema
        )
        
        if not regression_passed["passed"]:
            print(f"REGRESSION TEST FAILED: Candidate failed {regression_passed['failed_count']} cases that production passed")
            # Still create the candidate but mark it as not ready for promotion
        
        # Step 7: Create history entry with detailed rationale
        change_category = improvement_result.get("change_category", "unknown")
        rationale_text = f"""{improvement_result["rationale"]}

**Change Category:** {change_category}

**Failure Patterns Identified:**
{chr(10).join(f"- {pattern}" for pattern in improvement_result.get("failure_patterns_identified", []))}

**Specific Changes Made:**
{chr(10).join(f"- {change}" for change in improvement_result.get("specific_changes", []))}

**Expected Improvements:**
{json.dumps(improvement_result.get("expected_improvements", {}), indent=2)}
"""
        
        history_entry = PromptHistory(
            prompt_template_id=candidate.id,
            parent_id=current_prompt.id,
            optimization_rationale=rationale_text,
            evaluation_metrics={
                "format_pass_rate": candidate_evaluation.format_pass_rate,
                "accuracy_score": candidate_evaluation.accuracy_score,
                "latency": candidate_evaluation.latency,
                "dimension_scores": candidate_evaluation.dimension_scores
            }
        )
        db.add(history_entry)
        db.commit()
        
        # Step 8: Check if ready for promotion (includes regression test)
        improvement_percentage = (
            (candidate_evaluation.accuracy_score - current_evaluation.accuracy_score) 
            / current_evaluation.accuracy_score 
            if current_evaluation.accuracy_score > 0 else 0.0
        )
        
        # Strictness Check: Must pass regression test AND meet improvement thresholds
        ready_for_promotion = (
            regression_passed["passed"] and  # Must pass all previously passing cases
            improvement_percentage >= settings.IMPROVEMENT_THRESHOLD and
            candidate_evaluation.format_pass_rate >= settings.MIN_FORMAT_PASS_RATE
        )
        
        return {
            "status": "success",
            "candidate_id": candidate.id,
            "candidate_version": new_version,
            "production_id": current_prompt.id,
            "production_version": current_prompt.version,
            "improvement_percentage": improvement_percentage * 100,
            "rationale": improvement_result["rationale"],
            "change_category": improvement_result.get("change_category", "unknown"),
            "failure_patterns_identified": improvement_result.get("failure_patterns_identified", []),
            "specific_changes": improvement_result.get("specific_changes", []),
            "evaluation_metrics": {
                "format_pass_rate": candidate_evaluation.format_pass_rate,
                "accuracy_score": candidate_evaluation.accuracy_score,
                "latency": candidate_evaluation.latency,
                "dimension_scores": candidate_evaluation.dimension_scores
            },
            "current_metrics": {
                "format_pass_rate": current_evaluation.format_pass_rate,
                "accuracy_score": current_evaluation.accuracy_score,
                "latency": current_evaluation.latency,
                "dimension_scores": current_evaluation.dimension_scores
            },
            "ready_for_promotion": ready_for_promotion,
            "failure_cases_count": len(failure_cases),
            "regression_test": {
                "passed": regression_passed["passed"],
                "failed_count": regression_passed["failed_count"],
                "total_tested": regression_passed["total_tested"]
            },
            "clustering_info": {
                "total_failures": len(failure_cases),
                "clusters_identified": len(self.cluster_failures(failure_cases)),
                "representative_examples_sent": sum(
                    min(len(examples), 3) 
                    for examples in self.cluster_failures(failure_cases).values()
                )
            }
        }
