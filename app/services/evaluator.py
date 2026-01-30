"""
Evaluation Engine - Multi-layered scoring system for prompt versions.
Implements deterministic checks and LLM-as-a-Judge blinded evaluation using LangChain's evaluation framework.

This evaluator uses:
- LangChain's structured output parsing for consistent judge responses
- Multi-dimensional evaluation criteria (correctness, relevance, completeness, etc.)
- Blinded evaluation pattern (judge doesn't know which prompt version generated the output)
- Deterministic validation (JSON schema, regex patterns)
"""
import json
import re
import time
from typing import Dict, List, Any, Optional
from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain.output_parsers import PydanticOutputParser
from langchain_core.pydantic_v1 import BaseModel as LangChainBaseModel, Field as LangChainField
from pydantic import BaseModel, Field
import jsonschema
from app.core.config import settings


class EvaluationResult(BaseModel):
    """Result of evaluating a prompt version."""
    format_pass_rate: float = Field(..., description="Percentage of outputs that pass format validation")
    accuracy_score: float = Field(..., description="Average LLM-as-a-Judge score (0-1, normalized from 1-10)")
    latency: float = Field(..., description="Average latency in seconds")
    total_tests: int = Field(..., description="Total number of test cases")
    passed_tests: int = Field(..., description="Number of tests that passed format validation")
    judge_scores: List[float] = Field(..., description="Individual judge scores for each test case (0-1)")
    dimension_scores: Dict[str, float] = Field(
        default_factory=dict,
        description="Average scores per dimension (correctness, relevance, etc.)"
    )


class JudgeEvaluationOutput(LangChainBaseModel):
    """Structured output from the LLM judge."""
    correctness: float = LangChainField(
        description="Is the output factually correct and addresses the input appropriately? (0.0-1.0)",
        ge=0.0,
        le=1.0
    )
    relevance: float = LangChainField(
        description="Is the output relevant to the input and context? (0.0-1.0)",
        ge=0.0,
        le=1.0
    )
    completeness: float = LangChainField(
        description="Is all required information present? (0.0-1.0)",
        ge=0.0,
        le=1.0
    )
    conciseness: float = LangChainField(
        description="Is the output appropriately detailed (not too brief, not too verbose)? (0.0-1.0)",
        ge=0.0,
        le=1.0
    )
    coherence: float = LangChainField(
        description="Is the output internally consistent and coherent? (0.0-1.0)",
        ge=0.0,
        le=1.0
    )
    format_compliance: float = LangChainField(
        description="Does the output match the expected format/structure? (0.0-1.0)",
        ge=0.0,
        le=1.0
    )
    overall_score: float = LangChainField(
        description="Overall quality score (0.0-1.0)",
        ge=0.0,
        le=1.0
    )
    reasoning: str = LangChainField(
        description="Brief explanation of the scores",
        default=""
    )


class Evaluator:
    """
    Multi-layered evaluation engine using LangChain's evaluation patterns.
    
    Layers:
    1. Deterministic: JSON validation and Regex checks
    2. LLM-as-a-Judge: Blinded evaluation using LangChain's evaluation criteria
    """
    
    def __init__(self):
        """Initialize the evaluator with judge LLM."""
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY must be set in environment")
        
        # Judge LLM with structured output parser
        self.judge_llm = ChatOpenAI(
            model=settings.JUDGE_MODEL,
            temperature=0.0,  # Deterministic judging
            api_key=settings.OPENAI_API_KEY
        )
        
        # Generation LLM for executing prompts
        self.generation_llm = ChatOpenAI(
            model=settings.GENERATION_MODEL,
            temperature=0.7,
            api_key=settings.OPENAI_API_KEY
        )
        
        # Structured output parser for judge responses
        self.judge_parser = PydanticOutputParser(pydantic_object=JudgeEvaluationOutput)
        
        # LangChain evaluation criteria (standard dimensions)
        self.evaluation_dimensions = [
            "correctness",
            "relevance", 
            "completeness",
            "conciseness",
            "coherence",
            "format_compliance"
        ]
    
    def validate_json(self, output: str, schema: Dict[str, Any]) -> bool:
        """
        Validate output against JSON schema.
        
        Args:
            output: The output string to validate
            schema: JSON schema to validate against
            
        Returns:
            True if valid, False otherwise
        """
        try:
            # Try to parse as JSON
            parsed = json.loads(output)
            # Validate against schema
            jsonschema.validate(instance=parsed, schema=schema)
            return True
        except (json.JSONDecodeError, jsonschema.ValidationError):
            return False
    
    def validate_regex(self, output: str, pattern: str) -> bool:
        """
        Validate output against regex pattern.
        
        Args:
            output: The output string to validate
            pattern: Regex pattern to match against
            
        Returns:
            True if matches, False otherwise
        """
        try:
            return bool(re.match(pattern, output))
        except re.error:
            return False
    
    def deterministic_check(self, output: str, output_schema: Dict[str, Any]) -> bool:
        """
        Perform deterministic validation checks.
        
        Args:
            output: The output string to validate
            output_schema: JSON schema or validation rules
            
        Returns:
            True if passes all deterministic checks
        """
        if not output_schema:
            return True  # No schema means no validation
        
        # Check for JSON schema validation
        if "type" in output_schema or "$schema" in output_schema:
            return self.validate_json(output, output_schema)
        
        # Check for regex pattern
        if "pattern" in output_schema:
            return self.validate_regex(output, output_schema["pattern"])
        
        return True
    
    def create_judge_prompt_template(self) -> ChatPromptTemplate:
        """
        Create a LangChain prompt template for blinded evaluation.
        The judge should not know which version generated which response.
        
        Returns:
            ChatPromptTemplate for the judge
        """
        # Get the format instructions from the parser
        format_instructions = self.judge_parser.get_format_instructions()
        
        template = """You are an expert evaluator assessing the quality of an AI system's output. 
You are performing a BLINDED evaluation - you do not know which prompt version generated the output.

**Input:**
{input_data}

**Expected Output (Golden Standard):**
{expected_output}

**Actual Output (to evaluate):**
{actual_output}

**Evaluation Criteria:**
Evaluate the output on the following dimensions (score 0.0 to 1.0 for each):

1. **Correctness**: Is the output factually correct and addresses the input appropriately?
   - 1.0: Completely correct and fully addresses the input
   - 0.5: Partially correct or partially addresses the input
   - 0.0: Incorrect or does not address the input

2. **Relevance**: Is the output relevant to the input and context?
   - 1.0: Highly relevant and contextually appropriate
   - 0.5: Somewhat relevant but may miss context
   - 0.0: Not relevant or off-topic

3. **Completeness**: Is all required information present?
   - 1.0: All required information is present
   - 0.5: Most information present but some gaps
   - 0.0: Missing critical information

4. **Conciseness**: Is the output appropriately detailed (not too brief, not too verbose)?
   - 1.0: Perfectly balanced detail level
   - 0.5: Slightly too brief or verbose
   - 0.0: Too brief or excessively verbose

5. **Coherence**: Is the output internally consistent and coherent?
   - 1.0: Highly coherent and well-structured
   - 0.5: Mostly coherent with minor issues
   - 0.0: Incoherent or poorly structured

6. **Format Compliance**: Does the output match the expected format/structure?
   - 1.0: Perfectly matches expected format
   - 0.5: Mostly matches with minor deviations
   - 0.0: Does not match expected format

**Instructions:**
1. Evaluate the "Actual Output" against the "Expected Output" and input.
2. Score each dimension from 0.0 to 1.0.
3. Calculate an overall_score as the weighted average (correctness and relevance weighted higher).
4. Provide brief reasoning for your scores.
5. Be strict but fair in your evaluation.

{format_instructions}"""
        
        return ChatPromptTemplate.from_template(template)
    
    
    async def llm_judge_score(
        self,
        input_data: Dict[str, Any],
        expected_output: str,
        actual_output: str
    ) -> Dict[str, Any]:
        """
        Get LLM-as-a-Judge score using LangChain's evaluation pattern with structured output.
        
        Uses LangChain's PydanticOutputParser for consistent, structured responses from the judge LLM.
        This implements the LLM-as-a-Judge pattern with blinded evaluation.
        
        Args:
            input_data: The input to the prompt
            expected_output: The expected/golden output
            actual_output: The actual output from the prompt
            
        Returns:
            Dict with dimension scores and overall score
        """
        try:
            # Create the judge prompt template
            prompt_template = self.create_judge_prompt_template()
            
            # Format the prompt with all required variables
            format_instructions = self.judge_parser.get_format_instructions()
            formatted_prompt = prompt_template.format_messages(
                input_data=json.dumps(input_data, indent=2),
                expected_output=expected_output,
                actual_output=actual_output,
                format_instructions=format_instructions
            )
            
            # Get judge response
            response = await self.judge_llm.ainvoke(formatted_prompt)
            
            # Parse structured output using LangChain's PydanticOutputParser
            parsed_output = self.judge_parser.parse(response.content)
            
            # Convert to dict
            scores = {
                "correctness": parsed_output.correctness,
                "relevance": parsed_output.relevance,
                "completeness": parsed_output.completeness,
                "conciseness": parsed_output.conciseness,
                "coherence": parsed_output.coherence,
                "format_compliance": parsed_output.format_compliance,
                "overall_score": parsed_output.overall_score,
                "reasoning": parsed_output.reasoning
            }
            
            return scores
            
        except Exception as e:
            print(f"Error in LLM judging: {e}")
            # Fallback: return default scores
            return {
                "correctness": 0.5,
                "relevance": 0.5,
                "completeness": 0.5,
                "conciseness": 0.5,
                "coherence": 0.5,
                "format_compliance": 0.5,
                "overall_score": 0.5,
                "reasoning": f"Error during evaluation: {str(e)}"
            }
    
    async def evaluate_prompt(
        self,
        template_string: str,
        input_variables: List[str],
        golden_dataset: List[Dict[str, Any]],
        output_schema: Optional[Dict[str, Any]] = None
    ) -> EvaluationResult:
        """
        Evaluate a prompt version against a golden dataset using LangChain's evaluation framework.
        
        Args:
            template_string: The prompt template
            input_variables: List of input variable names
            golden_dataset: List of {input: {...}, expected_output: "..."} dicts
            output_schema: JSON schema for output validation
            
        Returns:
            EvaluationResult with aggregate metrics
        """
        format_passed = 0
        judge_scores = []
        dimension_scores = {dim: [] for dim in self.evaluation_dimensions}
        latencies = []
        
        # Create LangChain prompt template
        prompt_template = ChatPromptTemplate.from_template(template_string)
        
        for test_case in golden_dataset:
            inputs = test_case.get("input", {})
            expected_output = test_case.get("expected_output", "")
            
            # Execute prompt and measure latency
            start_time = time.time()
            try:
                chain = prompt_template | self.generation_llm
                response = await chain.ainvoke(inputs)
                actual_output = response.content
                latency = time.time() - start_time
                latencies.append(latency)
            except Exception as e:
                print(f"Error executing prompt: {e}")
                actual_output = ""
                latencies.append(0.0)
            
            # Deterministic validation
            format_passed_flag = self.deterministic_check(actual_output, output_schema or {})
            if format_passed_flag:
                format_passed += 1
            
            # LLM-as-a-Judge scoring (blinded) using LangChain evaluation pattern
            judge_result = await self.llm_judge_score(inputs, expected_output, actual_output)
            
            # Store overall score
            judge_scores.append(judge_result["overall_score"])
            
            # Aggregate dimension scores
            for dim in self.evaluation_dimensions:
                if dim in judge_result:
                    dimension_scores[dim].append(judge_result[dim])
        
        # Calculate aggregate metrics
        total_tests = len(golden_dataset)
        format_pass_rate = format_passed / total_tests if total_tests > 0 else 0.0
        accuracy_score = sum(judge_scores) / len(judge_scores) if judge_scores else 0.0
        avg_latency = sum(latencies) / len(latencies) if latencies else 0.0
        
        # Calculate average dimension scores
        avg_dimension_scores = {
            dim: sum(scores) / len(scores) if scores else 0.0
            for dim, scores in dimension_scores.items()
        }
        
        return EvaluationResult(
            format_pass_rate=format_pass_rate,
            accuracy_score=accuracy_score,
            latency=avg_latency,
            total_tests=total_tests,
            passed_tests=format_passed,
            judge_scores=judge_scores,
            dimension_scores=avg_dimension_scores
        )
