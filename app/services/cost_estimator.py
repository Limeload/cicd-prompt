"""
Cost Estimation Service - Calculates and tracks LLM API costs.
Provides cost estimation before running optimization and tracks actual costs.
"""
from typing import Dict, Any, Optional
from app.core.config import settings


class CostEstimator:
    """
    Estimates and tracks LLM API costs for prompt optimization.

    Token pricing (as of Jan 2026):
    - GPT-4 Turbo: $0.01 / 1K input tokens, $0.03 / 1K output tokens
    - GPT-3.5 Turbo: $0.005 / 1K input tokens, $0.0015 / 1K output tokens
    """

    # Token pricing in USD per 1K tokens
    PRICING = {
        "gpt-4-turbo": {
            "input": 0.01,      # $0.01 per 1K input tokens
            "output": 0.03      # $0.03 per 1K output tokens
        },
        "gpt-4": {
            "input": 0.03,      # $0.03 per 1K input tokens
            "output": 0.06      # $0.06 per 1K output tokens
        },
        "gpt-3.5-turbo": {
            "input": 0.005,     # $0.005 per 1K input tokens
            "output": 0.0015    # $0.0015 per 1K output tokens
        }
    }

    # Estimated token counts for common operations
    ESTIMATED_TOKENS = {
        "judge_prompt_overhead": 400,           # System prompt + format instructions
        "avg_input_tokens": 200,                # Average input to prompt
        "avg_output_tokens": 150,               # Average output from prompt
        "meta_prompt_overhead": 800,            # System prompt + failure analysis setup
        "avg_judge_response_tokens": 250,       # Average judge evaluation response
        "avg_meta_prompt_response_tokens": 400  # Average meta-prompt revision
    }

    def __init__(self):
        """Initialize cost estimator."""
        self.total_cost_tracked = 0.0
        self.cost_breakdown = {
            "judge_evaluations": 0.0,
            "prompt_executions": 0.0,
            "meta_prompt_generations": 0.0,
            "total": 0.0
        }

    def estimate_judge_evaluation_cost(self, num_test_cases: int) -> Dict[str, Any]:
        """
        Estimate cost of evaluating a prompt with LLM-as-a-Judge.

        Args:
            num_test_cases: Number of test cases to evaluate

        Returns:
            Dict with cost breakdown and total cost
        """
        judge_model = settings.JUDGE_MODEL
        pricing = self.PRICING.get(judge_model, self.PRICING["gpt-4-turbo"])

        # Input tokens: judge prompt overhead + input data + expected output + actual output
        input_tokens_per_case = (
            self.ESTIMATED_TOKENS["judge_prompt_overhead"] +
            self.ESTIMATED_TOKENS["avg_input_tokens"] +
            self.ESTIMATED_TOKENS["avg_output_tokens"] * 2  # Expected + actual
        )
        total_input_tokens = input_tokens_per_case * num_test_cases

        # Output tokens: judge response
        output_tokens_per_case = self.ESTIMATED_TOKENS["avg_judge_response_tokens"]
        total_output_tokens = output_tokens_per_case * num_test_cases

        input_cost = (total_input_tokens / 1000) * pricing["input"]
        output_cost = (total_output_tokens / 1000) * pricing["output"]
        total_cost = input_cost + output_cost

        return {
            "operation": "judge_evaluation",
            "model": judge_model,
            "num_test_cases": num_test_cases,
            "input_tokens": int(total_input_tokens),
            "output_tokens": int(total_output_tokens),
            "input_cost": round(input_cost, 6),
            "output_cost": round(output_cost, 6),
            "total_cost": round(total_cost, 6)
        }

    def estimate_prompt_execution_cost(self, num_test_cases: int) -> Dict[str, Any]:
        """
        Estimate cost of executing a prompt against a dataset.

        Args:
            num_test_cases: Number of test cases

        Returns:
            Dict with cost breakdown and total cost
        """
        gen_model = settings.GENERATION_MODEL
        pricing = self.PRICING.get(gen_model, self.PRICING["gpt-3.5-turbo"])

        # Input tokens: prompt template + input data
        input_tokens_per_case = (
            self.ESTIMATED_TOKENS["avg_input_tokens"]
        )
        total_input_tokens = input_tokens_per_case * num_test_cases

        # Output tokens: prompt response
        output_tokens_per_case = self.ESTIMATED_TOKENS["avg_output_tokens"]
        total_output_tokens = output_tokens_per_case * num_test_cases

        input_cost = (total_input_tokens / 1000) * pricing["input"]
        output_cost = (total_output_tokens / 1000) * pricing["output"]
        total_cost = input_cost + output_cost

        return {
            "operation": "prompt_execution",
            "model": gen_model,
            "num_test_cases": num_test_cases,
            "input_tokens": int(total_input_tokens),
            "output_tokens": int(total_output_tokens),
            "input_cost": round(input_cost, 6),
            "output_cost": round(output_cost, 6),
            "total_cost": round(total_cost, 6)
        }

    def estimate_optimization_cost(self, num_test_cases: int) -> Dict[str, Any]:
        """
        Estimate total cost of running a complete optimization loop.

        Steps:
        1. Evaluate current version (1x evaluation)
        2. Generate improved version (meta-prompt)
        3. Evaluate candidate version (1x evaluation)
        4. Run regression test (may involve additional execution)

        Args:
            num_test_cases: Number of test cases in golden dataset

        Returns:
            Dict with detailed cost breakdown
        """
        gen_model = settings.GENERATION_MODEL
        judge_model = settings.JUDGE_MODEL
        gen_pricing = self.PRICING.get(gen_model, self.PRICING["gpt-3.5-turbo"])
        judge_pricing = self.PRICING.get(judge_model, self.PRICING["gpt-4-turbo"])

        costs = {}
        total_cost = 0.0

        # Step 1 & 3: Evaluate current version (1st pass)
        eval_current = self.estimate_judge_evaluation_cost(num_test_cases)
        costs["evaluate_current"] = eval_current
        total_cost += eval_current["total_cost"]

        # Step 2: Execute current version to collect outputs
        exec_current = self.estimate_prompt_execution_cost(num_test_cases)
        costs["execute_current"] = exec_current
        total_cost += exec_current["total_cost"]

        # Step 2b: Meta-prompt generation (typically 1 call with multiple failure examples)
        meta_input_tokens = (
            self.ESTIMATED_TOKENS["meta_prompt_overhead"] +
            (self.ESTIMATED_TOKENS["avg_input_tokens"] * 3)  # ~3 failure examples
        )
        meta_output_tokens = self.ESTIMATED_TOKENS["avg_meta_prompt_response_tokens"]

        meta_input_cost = (meta_input_tokens / 1000) * gen_pricing["input"]
        meta_output_cost = (meta_output_tokens / 1000) * gen_pricing["output"]
        meta_total_cost = meta_input_cost + meta_output_cost

        costs["meta_prompt"] = {
            "operation": "meta_prompt_generation",
            "model": gen_model,
            "input_tokens": meta_input_tokens,
            "output_tokens": meta_output_tokens,
            "input_cost": round(meta_input_cost, 6),
            "output_cost": round(meta_output_cost, 6),
            "total_cost": round(meta_total_cost, 6)
        }
        total_cost += meta_total_cost

        # Step 3: Execute candidate version
        exec_candidate = self.estimate_prompt_execution_cost(num_test_cases)
        costs["execute_candidate"] = exec_candidate
        total_cost += exec_candidate["total_cost"]

        # Step 4: Evaluate candidate version
        eval_candidate = self.estimate_judge_evaluation_cost(num_test_cases)
        costs["evaluate_candidate"] = eval_candidate
        total_cost += eval_candidate["total_cost"]

        # Step 5: Regression test (execute candidate on success cases, typically ~30% of test cases)
        regression_cases = max(1, int(num_test_cases * 0.3))
        exec_regression = self.estimate_prompt_execution_cost(regression_cases)
        exec_regression["operation"] = "regression_test_execution"
        costs["regression_test"] = exec_regression
        total_cost += exec_regression["total_cost"]

        return {
            "optimization_loop": costs,
            "num_test_cases": num_test_cases,
            "total_estimated_cost": round(total_cost, 6),
            "cost_per_test_case": round(total_cost / num_test_cases, 6),
            "currency": "USD"
        }

    def track_cost(self, operation: str, input_tokens: int, output_tokens: int, model: str) -> float:
        """
        Track actual LLM API usage cost.

        Args:
            operation: Type of operation (judge_eval, execution, etc.)
            input_tokens: Number of input tokens used
            output_tokens: Number of output tokens used
            model: Model name

        Returns:
            Cost in USD for this operation
        """
        pricing = self.PRICING.get(model, self.PRICING["gpt-3.5-turbo"])

        input_cost = (input_tokens / 1000) * pricing["input"]
        output_cost = (output_tokens / 1000) * pricing["output"]
        operation_cost = input_cost + output_cost

        # Track by operation type
        if operation == "judge_eval":
            self.cost_breakdown["judge_evaluations"] += operation_cost
        elif operation == "execution":
            self.cost_breakdown["prompt_executions"] += operation_cost
        elif operation == "meta_prompt":
            self.cost_breakdown["meta_prompt_generations"] += operation_cost

        self.cost_breakdown["total"] += operation_cost
        self.total_cost_tracked += operation_cost

        return round(operation_cost, 6)

    def get_cost_summary(self) -> Dict[str, Any]:
        """Get summary of tracked costs."""
        return {
            "total_cost_tracked": round(self.total_cost_tracked, 6),
            "cost_breakdown": {
                k: round(v, 6) for k, v in self.cost_breakdown.items()
            },
            "currency": "USD"
        }

    def reset_tracking(self) -> None:
        """Reset cost tracking."""
        self.total_cost_tracked = 0.0
        self.cost_breakdown = {
            "judge_evaluations": 0.0,
            "prompt_executions": 0.0,
            "meta_prompt_generations": 0.0,
            "total": 0.0
        }
