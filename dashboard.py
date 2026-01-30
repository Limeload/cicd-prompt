"""
Streamlit Dashboard for CI/CD for Prompts API
"""
import streamlit as st
import requests
import json
from typing import Dict, Any, List, Optional
from datetime import datetime
import pandas as pd

# Configuration
API_BASE_URL = "http://localhost:8000"
API_PREFIX = f"{API_BASE_URL}/prompts"

# Page configuration
st.set_page_config(
    page_title="CI/CD for Prompts Dashboard",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
    <style>
    .stMetric {
        background-color: #f0f2f6;
        padding: 10px;
        border-radius: 5px;
    }
    .prompt-box {
        background-color: #f8f9fa;
        padding: 15px;
        border-radius: 5px;
        border-left: 4px solid #1f77b4;
        margin: 10px 0;
    }
    .production-badge {
        background-color: #28a745;
        color: white;
        padding: 3px 8px;
        border-radius: 3px;
        font-size: 0.8em;
        font-weight: bold;
    }
    .candidate-badge {
        background-color: #ffc107;
        color: black;
        padding: 3px 8px;
        border-radius: 3px;
        font-size: 0.8em;
        font-weight: bold;
    }
    </style>
""", unsafe_allow_html=True)


def make_request(method: str, endpoint: str, data: Optional[Dict] = None) -> tuple[Any, Optional[str]]:
    """Make HTTP request to API and return response or error."""
    try:
        url = f"{API_BASE_URL}{endpoint}"
        if method == "GET":
            response = requests.get(url, params=data if data else None)
        elif method == "POST":
            response = requests.post(url, json=data)
        else:
            return None, f"Unsupported method: {method}"
        
        if response.status_code == 200 or response.status_code == 201:
            return response.json(), None
        else:
            return None, f"Error {response.status_code}: {response.text}"
    except requests.exceptions.ConnectionError:
        return None, "Cannot connect to API. Make sure the backend is running on http://localhost:8000"
    except Exception as e:
        return None, str(e)


def get_all_prompts(slug: Optional[str] = None) -> tuple[List[Dict], Optional[str]]:
    """Get all prompts, optionally filtered by slug."""
    params = {"slug": slug} if slug else None
    return make_request("GET", "/prompts", params)


def get_prompt_by_slug(slug: str) -> tuple[Optional[Dict], Optional[str]]:
    """Get production prompt by slug."""
    return make_request("GET", f"/prompts/{slug}")


def create_prompt(prompt_data: Dict) -> tuple[Optional[Dict], Optional[str]]:
    """Create a new prompt."""
    return make_request("POST", "/prompts", prompt_data)


def generate_prompt(slug: str, inputs: Dict, enable_shadow: bool = True) -> tuple[Optional[Dict], Optional[str]]:
    """Generate output from a prompt."""
    # Try both POST (as per README example) and GET (as per code definition)
    try:
        url = f"{API_BASE_URL}/prompts/generate/{slug}"
        params = {"enable_shadow_deployment": enable_shadow}
        data = {"inputs": inputs}
        
        # Try POST first (more standard, matches README example)
        response = requests.post(url, json=data, params=params)
        if response.status_code in [200, 201]:
            return response.json(), None
        
        # Fallback to GET (as defined in backend code)
        response = requests.get(url, json=data, params=params)
        if response.status_code in [200, 201]:
            return response.json(), None
        
        return None, f"Error {response.status_code}: {response.text}"
    except requests.exceptions.ConnectionError:
        return None, "Cannot connect to API. Make sure the backend is running on http://localhost:8000"
    except Exception as e:
        return None, str(e)


def optimize_prompt(prompt_id: int, golden_dataset: List[Dict]) -> tuple[Optional[Dict], Optional[str]]:
    """Optimize a prompt."""
    data = {"golden_dataset": golden_dataset}
    return make_request("POST", f"/prompts/{prompt_id}/optimize", data)


def get_diff(prompt_id: int) -> tuple[Optional[Dict], Optional[str]]:
    """Get diff between candidate and production."""
    return make_request("GET", f"/prompts/{prompt_id}/diff")


def promote_prompt(prompt_id: int) -> tuple[Optional[Dict], Optional[str]]:
    """Promote a candidate to production."""
    return make_request("POST", f"/prompts/{prompt_id}/promote")


def get_evaluation_history(slug: str) -> tuple[List[Dict], Optional[str]]:
    """Get evaluation history for a slug."""
    return make_request("GET", f"/prompts/{slug}/evaluation-history")


def get_shadow_deployment_logs(production_id: Optional[int] = None, candidate_id: Optional[int] = None, limit: int = 100) -> tuple[List[Dict], Optional[str]]:
    """Get shadow deployment logs."""
    params = {}
    if production_id:
        params["production_prompt_id"] = production_id
    if candidate_id:
        params["candidate_prompt_id"] = candidate_id
    params["limit"] = limit
    return make_request("GET", "/prompts/shadow-deployment/logs", params)


def get_shadow_deployment_statistics(production_id: int, candidate_id: int) -> tuple[Optional[Dict], Optional[str]]:
    """Get shadow deployment statistics."""
    params = {
        "production_prompt_id": production_id,
        "candidate_prompt_id": candidate_id
    }
    return make_request("GET", "/prompts/shadow-deployment/statistics", params)


    # Sidebar
with st.sidebar:
    st.title("Prompt Engineering Command Center")
    st.markdown("*Where prompts become production-ready*")
    st.markdown("---")
    
    # API Status Check
    health_response = requests.get(f"{API_BASE_URL}/health")
    if health_response.status_code == 200:
        st.success("API Connected - All systems operational")
    else:
        st.error("API Not Available - Check backend connection")
    
    st.markdown("---")
    
    with st.expander("Quick Stats"):
        prompts, _ = get_all_prompts()
        if prompts:
            total = len(prompts)
            production = sum(1 for p in prompts if p.get("is_production"))
            drafts = total - production
            st.metric("Total Prompts", total)
            st.metric("In Production", production)
            st.metric("Draft Versions", drafts)
        else:
            st.info("No prompts yet")
    
    st.markdown("---")
    st.markdown("### Navigation")
    
    page = st.radio(
        "Select Page",
        [
            "Registry - Browse & Manage",
            "Generate - Test & Execute",
            "Optimize - Self-Improvement Loop",
            "Shadow Deployment - Real-World Testing",
            "Evaluation History - Performance Leaderboard",
            "Compare Versions - Side-by-Side Analysis"
        ],
        label_visibility="collapsed"
    )


# Main Content
if page == "Registry - Browse & Manage":
    st.title("Prompt Registry")
    st.markdown("**Your prompt library - versioned, tracked, and ready for production**")
    
    with st.expander("Pro Tip: Understanding the Registry"):
        st.markdown("""
        **Think of this as your prompt version control system:**
        - Each prompt has a unique slug (like a repository name)
        - Versions follow semantic versioning (1.0.0, 1.1.0, etc.)
        - Only one version per slug can be marked as production (LIVE)
        - Draft versions are candidates waiting for promotion
        - Use the diff view to see exactly what changed between versions
        """)
    
    # Filter by slug
    col1, col2 = st.columns([3, 1])
    with col1:
        filter_slug = st.text_input("Filter by Slug (optional)", placeholder="e.g., customer-support")
    with col2:
        refresh_btn = st.button("Refresh Data")
    
    # Get prompts
    prompts, error = get_all_prompts(filter_slug if filter_slug else None)
    
    if error:
        st.error(f"Error: {error}")
    elif prompts:
        st.success(f"Found {len(prompts)} prompt(s)")
        
        # Display prompts in a table
        df_data = []
        for prompt in prompts:
            df_data.append({
                "ID": prompt.get("id"),
                "Slug": prompt.get("slug"),
                "Version": prompt.get("version"),
                "Production": "LIVE" if prompt.get("is_production") else "DRAFT",
                "Created": prompt.get("created_at", "")[:10] if prompt.get("created_at") else "",
                "Input Variables": ", ".join(prompt.get("input_variables", [])) or "None",
            })
        
        df = pd.DataFrame(df_data)
        st.dataframe(df, use_container_width=True, hide_index=True)
        
        # Detailed view
        st.markdown("---")
        st.subheader("Prompt Details - Deep Dive")
        
        if prompts:
            prompt_options = [f"{p['slug']} v{p['version']} {'(PROD)' if p['is_production'] else ''}" for p in prompts]
            selected_prompt_idx = st.selectbox("Select a prompt to view details", range(len(prompts)), format_func=lambda x: prompt_options[x])
            
            selected_prompt = prompts[selected_prompt_idx]
            
            col1, col2 = st.columns(2)
            with col1:
                st.metric("ID", selected_prompt.get("id"))
                st.metric("Slug", selected_prompt.get("slug"))
                st.metric("Version", selected_prompt.get("version"))
                st.metric("Production", "Yes" if selected_prompt.get("is_production") else "No")
            
            with col2:
                st.metric("Created", selected_prompt.get("created_at", "")[:19] if selected_prompt.get("created_at") else "N/A")
                st.metric("Updated", selected_prompt.get("updated_at", "")[:19] if selected_prompt.get("updated_at") else "N/A")
            
            st.markdown("### Template String")
            st.code(selected_prompt.get("template_string", ""), language="text")
            
            if selected_prompt.get("input_variables"):
                st.markdown("### Input Variables")
                st.write(selected_prompt.get("input_variables"))
            
            if selected_prompt.get("output_schema"):
                st.markdown("### Output Schema")
                st.json(selected_prompt.get("output_schema"))
            
            if selected_prompt.get("metadata"):
                st.markdown("### Metadata")
                st.json(selected_prompt.get("metadata"))
            
            # Promote button for non-production prompts
            if not selected_prompt.get("is_production"):
                if st.button("Promote to Production - Make It Live!", key=f"promote_{selected_prompt.get('id')}", type="primary"):
                    result, error = promote_prompt(selected_prompt.get("id"))
                    if error:
                        st.error(f"Error: {error}")
                    else:
                        st.success(f"Success! {result.get('message', 'Promoted successfully')}")
                        st.balloons()
                        st.rerun()
    else:
        st.info("No prompts found. Create a new prompt below.")
    
    # Create new prompt
    st.markdown("---")
    st.subheader("Create New Prompt - Build Something Great")
    
    with st.form("create_prompt_form"):
        col1, col2 = st.columns(2)
        with col1:
            new_slug = st.text_input("Slug *", placeholder="customer-support")
            new_version = st.text_input("Version *", placeholder="1.0.0", help="Semantic version (e.g., 1.0.0)")
            is_production = st.checkbox("Mark as Production", value=False)
        
        with col2:
            input_vars_str = st.text_input("Input Variables (comma-separated)", placeholder="question, context")
            output_schema_str = st.text_area("Output Schema (JSON)", placeholder='{"type": "string"}', height=100)
        
        template_string = st.text_area("Template String *", placeholder="You are a helpful assistant. {question}", height=150)
        metadata_str = st.text_area("Metadata (JSON)", placeholder='{"model_provider": "openai", "temperature": 0.7}', height=100)
        
        submitted = st.form_submit_button("Create Prompt")
        
        if submitted:
            if not new_slug or not new_version or not template_string:
                st.error("Please fill in all required fields (marked with *)")
            else:
                prompt_data = {
                    "slug": new_slug,
                    "version": new_version,
                    "template_string": template_string,
                    "is_production": is_production
                }
                
                if input_vars_str:
                    prompt_data["input_variables"] = [v.strip() for v in input_vars_str.split(",") if v.strip()]
                
                if output_schema_str:
                    try:
                        prompt_data["output_schema"] = json.loads(output_schema_str)
                    except json.JSONDecodeError:
                        st.error("Invalid JSON in Output Schema")
                        st.stop()
                
                if metadata_str:
                    try:
                        prompt_data["metadata"] = json.loads(metadata_str)
                    except json.JSONDecodeError:
                        st.error("Invalid JSON in Metadata")
                        st.stop()
                
                result, error = create_prompt(prompt_data)
                if error:
                    st.error(f"Error: {error}")
                else:
                    st.success("Prompt created successfully! Welcome to the registry.")
                    st.balloons()
                    st.rerun()


elif page == "Generate - Test & Execute":
    st.title("Generate Output")
    st.markdown("**Test your prompts in real-time - see the magic happen**")
    
    with st.expander("Pro Tip: Shadow Deployment"):
        st.markdown("""
        **What happens when you enable Shadow Deployment?**
        - Your production prompt runs normally and returns immediately
        - In the background, candidate prompts are tested with the same input
        - Both outputs are evaluated and compared
        - Results are logged for analysis - no user impact, pure insights!
        - This is how you safely test improvements without risking production
        """)
    
    # Get all prompts for selection
    prompts, error = get_all_prompts()
    
    if error:
        st.error(f"Error: {error}")
    elif prompts:
        # Filter to production prompts only
        production_prompts = [p for p in prompts if p.get("is_production")]
        
        if not production_prompts:
            st.warning("No production prompts found. Please create and mark a prompt as production first.")
        else:
            prompt_options = {f"{p['slug']} (v{p['version']})": p for p in production_prompts}
            selected_slug = st.selectbox("Select Prompt", list(prompt_options.keys()))
            selected_prompt = prompt_options[selected_slug]
            
            st.markdown("### Prompt Template")
            st.code(selected_prompt.get("template_string", ""), language="text")
            
            if selected_prompt.get("input_variables"):
                st.markdown("### Input Variables")
                inputs = {}
                
                for var in selected_prompt.get("input_variables", []):
                    inputs[var] = st.text_input(f"{var} *", key=f"input_{var}")
                
                enable_shadow = st.checkbox("Enable Shadow Deployment", value=True)
                
                if st.button("Generate Output - Let's Go!", type="primary"):
                    # Check if all inputs are provided
                    missing = [var for var in selected_prompt.get("input_variables", []) if not inputs.get(var)]
                    if missing:
                        st.error(f"Please provide values for: {', '.join(missing)}")
                    else:
                        with st.spinner("Generating output... This might take a moment..."):
                            result, error = generate_prompt(selected_prompt.get("slug"), inputs, enable_shadow)
                            
                            if error:
                                st.error(f"Error: {error}")
                            elif result:
                                st.success("Generation successful! Here's your output:")
                                
                                st.markdown("### Output")
                                st.write(result.get("output", ""))
                                
                                col1, col2, col3 = st.columns(3)
                                with col1:
                                    st.metric("Template ID", result.get("prompt_template_id"))
                                with col2:
                                    st.metric("Version", result.get("version"))
                                with col3:
                                    if result.get("metadata"):
                                        st.json(result.get("metadata"))
            else:
                st.info("This prompt has no input variables. Click Generate to execute.")
                enable_shadow = st.checkbox("Enable Shadow Deployment", value=True)
                
                if st.button("Generate Output - Let's Go!", type="primary"):
                    with st.spinner("Generating output... This might take a moment..."):
                        result, error = generate_prompt(selected_prompt.get("slug"), {}, enable_shadow)
                    
                    if error:
                        st.error(f"Error: {error}")
                    elif result:
                        st.success("Generation successful! Here's your output:")
                        st.markdown("### Output")
                        st.write(result.get("output", ""))
    else:
        st.info("No prompts found. Please create a prompt first.")


elif page == "Optimize - Self-Improvement Loop":
    st.title("Optimize Prompt")
    st.markdown("**Unleash the AI optimizer - watch your prompts evolve and improve**")
    
    with st.expander("Pro Tip: How the Optimizer Works"):
        st.markdown("""
        **The self-improvement magic:**
        1. **Evaluation Phase**: Tests your prompt against the golden dataset
        2. **Failure Analysis**: Identifies all failure cases and clusters them by type
        3. **Smart Sampling**: Selects representative examples from each failure cluster
        4. **Meta-Optimization**: An AI analyzes failures and generates improvements
        5. **Regression Testing**: Ensures the new version doesn't break what worked before
        6. **Promotion Check**: Only promotes if improvement threshold is met
        
        **The optimizer is smart enough to:**
        - Handle 100+ failures efficiently through clustering
        - Preserve what works (regression testing)
        - Explain its reasoning (rationale)
        - Categorize changes (logic, formatting, tone, instruction)
        """)
    
    # Get all prompts
    prompts, error = get_all_prompts()
    
    if error:
        st.error(f"Error: {error}")
    elif prompts:
        prompt_options = {f"{p['slug']} v{p['version']} (ID: {p['id']})": p for p in prompts}
        selected_prompt_str = st.selectbox("Select Prompt to Optimize", list(prompt_options.keys()))
        selected_prompt = prompt_options[selected_prompt_str]
        
        st.markdown("### Selected Prompt")
        st.code(selected_prompt.get("template_string", ""), language="text")
        
        st.markdown("---")
        st.subheader("Golden Dataset - Your Training Ground")
        st.markdown("Provide test cases with expected outputs. The optimizer will learn from failures and create a better version.")
        
        # Golden dataset input
        dataset_input = st.text_area(
            "Golden Dataset (JSON)",
            placeholder='''[
  {
    "input": {"question": "How do I reset my password?"},
    "expected_output": "To reset your password, go to Settings > Security > Reset Password."
  },
  {
    "input": {"question": "What is your return policy?"},
    "expected_output": "Our return policy allows returns within 30 days of purchase."
  }
]''',
            height=300
        )
        
        if st.button("Start Optimization - Begin the Journey", type="primary"):
            if not dataset_input:
                st.error("Please provide a golden dataset")
            else:
                try:
                    golden_dataset = json.loads(dataset_input)
                    
                    # Validate structure
                    if not isinstance(golden_dataset, list):
                        st.error("Golden dataset must be a list")
                    else:
                        for i, test_case in enumerate(golden_dataset):
                            if "input" not in test_case or "expected_output" not in test_case:
                                st.error(f"Test case {i+1} must have 'input' and 'expected_output' fields")
                                st.stop()
                        
                        with st.spinner("Optimizing prompt... The AI is analyzing failures, clustering errors, and crafting improvements. This may take a while - grab a coffee!"):
                            result, error = optimize_prompt(selected_prompt.get("id"), golden_dataset)
                            
                            if error:
                                st.error(f"Error: {error}")
                            elif result:
                                st.success("Optimization completed! Check out the improvements below.")
                                st.balloons()
                                
                                col1, col2 = st.columns(2)
                                with col1:
                                    st.metric("Improvement", f"{result.get('improvement_percentage', 0):.2%}")
                                    promotion_status = "Ready to Promote!" if result.get("ready_for_promotion") else "Needs More Work"
                                    st.metric("Promotion Status", promotion_status)
                                
                                with col2:
                                    st.metric("Candidate ID", result.get("candidate_id"))
                                    st.metric("Candidate Version", result.get("candidate_version"))
                                
                                st.markdown("### Optimization Rationale - Why These Changes?")
                                st.info(result.get("rationale", "N/A"))
                                
                                st.markdown("### Evaluation Metrics - The Numbers Don't Lie")
                                metrics = result.get("evaluation_metrics", {})
                                if metrics:
                                    metrics_df = pd.DataFrame([metrics])
                                    st.dataframe(metrics_df, use_container_width=True)
                                
                                # Show diff button
                                if st.button("View Diff - See What Changed", key="view_diff_after_optimize"):
                                    diff_result, diff_error = get_diff(result.get("candidate_id"))
                                    if diff_error:
                                        st.error(f"Error: {diff_error}")
                                    elif diff_result:
                                        st.markdown("### Template Diff")
                                        st.code(diff_result.get("template_diff", ""), language="diff")
                except json.JSONDecodeError:
                    st.error("Invalid JSON format")
    else:
        st.info("No prompts found. Please create a prompt first.")


elif page == "Shadow Deployment - Real-World Testing":
    st.title("Shadow Deployment")
    st.markdown("**Real-world testing without the risk - candidates run alongside production**")
    
    with st.expander("Pro Tip: Interpreting Shadow Deployment Results"):
        st.markdown("""
        **What do the numbers mean?**
        - **Win Rate > 70%**: Strong candidate! Consider promoting to production
        - **Win Rate 50-70%**: Moderate improvement. Collect more data to build confidence
        - **Win Rate < 50%**: Needs more optimization. The candidate isn't ready yet
        
        **Key Metrics:**
        - **Candidate Win Rate**: How often the candidate outperforms production
        - **Average Improvement**: Average score improvement percentage
        - **Success Rate**: How often candidate execution succeeds (vs. errors)
        
        **Remember**: Shadow deployment runs automatically on every production request (if enabled).
        You're getting real-world data without any user impact!
        """)
    
    # Get all prompts for filtering
    prompts, error = get_all_prompts()
    
    if error:
        st.error(f"Error: {error}")
    else:
        tab1, tab2 = st.tabs(["Execution Logs - Every Request Tracked", "Statistics - Performance Insights"])
        
        with tab1:
            st.subheader("Shadow Deployment Logs")
            
            if prompts:
                production_prompts = [p for p in prompts if p.get("is_production")]
                candidate_prompts = [p for p in prompts if not p.get("is_production")]
                
                col1, col2, col3 = st.columns(3)
                with col1:
                    prod_options = {f"{p['slug']} v{p['version']}": p['id'] for p in production_prompts}
                    selected_prod = st.selectbox("Production Prompt", ["All"] + list(prod_options.keys()))
                    prod_id = prod_options.get(selected_prod) if selected_prod != "All" else None
                
                with col2:
                    cand_options = {f"{p['slug']} v{p['version']}": p['id'] for p in candidate_prompts}
                    selected_cand = st.selectbox("Candidate Prompt", ["All"] + list(cand_options.keys()))
                    cand_id = cand_options.get(selected_cand) if selected_cand != "All" else None
                
                with col3:
                    limit = st.number_input("Limit", min_value=10, max_value=1000, value=100, step=10)
                
                if st.button("Load Logs - Fetch the Data"):
                    logs, error = get_shadow_deployment_logs(prod_id, cand_id, limit)
                    
                    if error:
                        st.error(f"Error: {error}")
                    elif logs:
                        st.success(f"Found {len(logs)} log(s)")
                        
                        # Display logs in a table
                        log_data = []
                        for log in logs:
                            log_data.append({
                                "ID": log.get("id"),
                                "Production ID": log.get("production_prompt_id"),
                                "Candidate ID": log.get("candidate_prompt_id"),
                                "Prod Score": f"{log.get('production_score', 0):.3f}" if log.get("production_score") else "N/A",
                                "Cand Score": f"{log.get('candidate_score', 0):.3f}" if log.get("candidate_score") else "N/A",
                                "Prod Latency": f"{log.get('production_latency', 0):.3f}s",
                                "Cand Latency": f"{log.get('candidate_latency', 0):.3f}s" if log.get("candidate_latency") else "N/A",
                                "Success": "SUCCESS" if log.get("candidate_execution_successful") else "FAILED",
                                "Created": log.get("created_at", "")[:19] if log.get("created_at") else ""
                            })
                        
                        df = pd.DataFrame(log_data)
                        st.dataframe(df, use_container_width=True, hide_index=True)
                        
                        # Detailed view
                        if logs:
                            selected_log_idx = st.selectbox("Select log for details", range(len(logs)), format_func=lambda x: f"Log {logs[x].get('id')}")
                            selected_log = logs[selected_log_idx]
                            
                            col1, col2 = st.columns(2)
                            with col1:
                                st.markdown("### Production Output")
                                st.write(selected_log.get("production_output", ""))
                                if selected_log.get("production_dimension_scores"):
                                    st.markdown("**Dimension Scores:**")
                                    st.json(selected_log.get("production_dimension_scores"))
                            
                            with col2:
                                st.markdown("### Candidate Output")
                                st.write(selected_log.get("candidate_output", "") if selected_log.get("candidate_output") else "N/A")
                                if selected_log.get("candidate_dimension_scores"):
                                    st.markdown("**Dimension Scores:**")
                                    st.json(selected_log.get("candidate_dimension_scores"))
                            
                            if selected_log.get("comparison_result"):
                                st.markdown("### Comparison Result")
                                st.json(selected_log.get("comparison_result"))
                    else:
                        st.info("No logs found")
            else:
                st.info("No prompts found")
        
        with tab2:
            st.subheader("Shadow Deployment Statistics")
            
            if prompts:
                production_prompts = [p for p in prompts if p.get("is_production")]
                candidate_prompts = [p for p in prompts if not p.get("is_production")]
                
                if not production_prompts or not candidate_prompts:
                    st.warning("Need at least one production and one candidate prompt for statistics")
                else:
                    col1, col2 = st.columns(2)
                    with col1:
                        prod_options = {f"{p['slug']} v{p['version']}": p['id'] for p in production_prompts}
                        selected_prod = st.selectbox("Production Prompt", list(prod_options.keys()), key="stats_prod")
                        prod_id = prod_options.get(selected_prod)
                    
                    with col2:
                        cand_options = {f"{p['slug']} v{p['version']}": p['id'] for p in candidate_prompts}
                        selected_cand = st.selectbox("Candidate Prompt", list(cand_options.keys()), key="stats_cand")
                        cand_id = cand_options.get(selected_cand)
                    
                    if st.button("Load Statistics - Crunch the Numbers", type="primary"):
                        stats, error = get_shadow_deployment_statistics(prod_id, cand_id)
                        
                        if error:
                            st.error(f"Error: {error}")
                        elif stats:
                            st.success("Statistics loaded - here's what the data tells us")
                            
                            col1, col2, col3, col4 = st.columns(4)
                            with col1:
                                st.metric("Total Logs", stats.get("total_logs", 0))
                                st.metric("Candidate Wins", stats.get("candidate_wins", 0))
                            
                            with col2:
                                st.metric("Success Rate", f"{stats.get('candidate_success_rate', 0):.2%}")
                                st.metric("Production Wins", stats.get("production_wins", 0))
                            
                            with col3:
                                st.metric("Avg Prod Score", f"{stats.get('avg_production_score', 0):.3f}")
                                st.metric("Win Rate", f"{stats.get('candidate_win_rate', 0):.2%}")
                            
                            with col4:
                                st.metric("Avg Cand Score", f"{stats.get('avg_candidate_score', 0):.3f}")
                                st.metric("Avg Improvement", f"{stats.get('avg_improvement_percent', 0):.2%}")
                            
                            # Interpretation
                            win_rate = stats.get("candidate_win_rate", 0)
                            if win_rate > 0.7:
                                st.success("**Strong candidate detected!** This looks ready for promotion. The numbers are in your favor.")
                            elif win_rate > 0.5:
                                st.info("**Moderate improvement observed.** Collect more data to build confidence before promoting.")
                            else:
                                st.warning("**Candidate underperforming.** The optimizer needs another pass to improve results.")
            else:
                st.info("No prompts found")


elif page == "Evaluation History - Performance Leaderboard":
    st.title("Evaluation History")
    st.markdown("**The leaderboard - see which versions are winning**")
    
    with st.expander("Pro Tip: Understanding the Leaderboard"):
        st.markdown("""
        **Metrics Explained:**
        - **Format Pass Rate**: Percentage of outputs that match the expected schema/format
        - **Accuracy Score**: Overall quality score (0-1) from LLM-as-a-Judge evaluation
        - **Latency**: Average response time in seconds
        - **Pass Rate**: How many test cases passed vs. total tests
        
        **The leaderboard shows:**
        - All versions of a prompt slug
        - Their performance metrics side-by-side
        - Which version is currently in production (LIVE)
        - The optimization rationale for each improvement
        
        **Pro tip**: Look for trends - are newer versions consistently better?
        """)
    
    # Get all prompts for slug selection
    prompts, error = get_all_prompts()
    
    if error:
        st.error(f"Error: {error}")
    elif prompts:
        # Get unique slugs
        slugs = sorted(set(p.get("slug") for p in prompts))
        selected_slug = st.selectbox("Select Slug", slugs)
        
        if st.button("Load History - Show Me the Leaderboard", type="primary"):
            history, error = get_evaluation_history(selected_slug)
            
            if error:
                st.error(f"Error: {error}")
            elif history:
                st.success(f"Found {len(history)} version(s)")
                
                # Create leaderboard
                leaderboard_data = []
                for entry in history:
                    leaderboard_data.append({
                        "ID": entry.get("id"),
                        "Version": entry.get("version"),
                        "Production": "LIVE" if entry.get("is_production") else "DRAFT",
                        "Format Pass Rate": f"{entry.get('format_pass_rate', 0):.2%}",
                        "Accuracy Score": f"{entry.get('accuracy_score', 0):.3f}",
                        "Latency": f"{entry.get('latency', 0):.3f}s",
                        "Total Tests": entry.get("total_tests", 0),
                        "Passed Tests": entry.get("passed_tests", 0),
                        "Created": entry.get("created_at", "")[:19] if entry.get("created_at") else ""
                    })
                
                df = pd.DataFrame(leaderboard_data)
                st.dataframe(df, use_container_width=True, hide_index=True)
                
                # Detailed view
                if history:
                    selected_entry_idx = st.selectbox("Select version for details", range(len(history)), format_func=lambda x: f"v{history[x].get('version')}")
                    selected_entry = history[selected_entry_idx]
                    
                    col1, col2, col3, col4 = st.columns(4)
                    with col1:
                        st.metric("Format Pass Rate", f"{selected_entry.get('format_pass_rate', 0):.2%}")
                    with col2:
                        st.metric("Accuracy Score", f"{selected_entry.get('accuracy_score', 0):.3f}")
                    with col3:
                        st.metric("Latency", f"{selected_entry.get('latency', 0):.3f}s")
                    with col4:
                        st.metric("Pass Rate", f"{selected_entry.get('passed_tests', 0)}/{selected_entry.get('total_tests', 0)}")
                    
                    if selected_entry.get("rationale"):
                        st.markdown("### Optimization Rationale - The AI's Reasoning")
                        st.info(selected_entry.get("rationale"))
            else:
                st.info("No evaluation history found for this slug")
    else:
        st.info("No prompts found")


elif page == "Compare Versions - Side-by-Side Analysis":
    st.title("Compare Versions")
    st.markdown("**Side-by-side comparison - see exactly what changed and why**")
    
    with st.expander("Pro Tip: Reading the Diff"):
        st.markdown("""
        **Understanding the template diff:**
        - Lines starting with `-` are from production (removed/changed)
        - Lines starting with `+` are from candidate (added/changed)
        - Lines with no prefix are unchanged context
        
        **What to look for:**
        - **Logic changes**: Instructions that change behavior
        - **Formatting changes**: Structure or style improvements
        - **Tone changes**: How the prompt communicates
        - **Instruction changes**: New guidance or constraints
        
        **Before promoting:**
        1. Review the rationale - does it make sense?
        2. Check metrics comparison - is there real improvement?
        3. Look at shadow deployment stats - how does it perform in production?
        4. Test manually if needed - sometimes you need to see it yourself
        """)
    
    # Get all prompts
    prompts, error = get_all_prompts()
    
    if error:
        st.error(f"Error: {error}")
    elif prompts:
        # Filter to candidate prompts (non-production)
        candidate_prompts = [p for p in prompts if not p.get("is_production")]
        
        if not candidate_prompts:
            st.warning("No candidate prompts found. Create a candidate version first (e.g., through optimization).")
        else:
            prompt_options = {f"{p['slug']} v{p['version']} (ID: {p['id']})": p for p in candidate_prompts}
            selected_prompt_str = st.selectbox("Select Candidate Prompt", list(prompt_options.keys()))
            selected_prompt = prompt_options[selected_prompt_str]
            
            if st.button("Compare Versions - Show Me the Difference", type="primary"):
                diff_result, error = get_diff(selected_prompt.get("id"))
                
                if error:
                    st.error(f"Error: {error}")
                elif diff_result:
                    candidate = diff_result.get("candidate", {})
                    production = diff_result.get("production", {})
                    
                    st.success("Comparison loaded")
                    
                    # Side-by-side comparison
                    col1, col2 = st.columns(2)
                    
                    with col1:
                        st.markdown("### Production Version")
                        st.metric("Version", production.get("version", ""))
                        st.metric("ID", production.get("id", ""))
                        st.markdown("**Template:**")
                        st.code(production.get("template_string", ""), language="text")
                    
                    with col2:
                        st.markdown("### Candidate Version")
                        st.metric("Version", candidate.get("version", ""))
                        st.metric("ID", candidate.get("id", ""))
                        st.markdown("**Template:**")
                        st.code(candidate.get("template_string", ""), language="text")
                    
                    st.markdown("---")
                    st.subheader("Template Diff - Line by Line Changes")
                    st.code(diff_result.get("template_diff", ""), language="diff")
                    
                    st.markdown("---")
                    st.subheader("Metrics Comparison - The Performance Story")
                    metrics = diff_result.get("metrics_comparison", {})
                    if metrics:
                        prod_metrics = metrics.get("production", {})
                        cand_metrics = metrics.get("candidate", {})
                        all_keys = set(list(prod_metrics.keys()) + list(cand_metrics.keys()))
                        comparison_data = []
                        for k in all_keys:
                            comparison_data.append({
                                "Metric": k,
                                "Production": prod_metrics.get(k, "N/A"),
                                "Candidate": cand_metrics.get(k, "N/A")
                            })
                        comparison_df = pd.DataFrame(comparison_data)
                        st.dataframe(comparison_df, use_container_width=True, hide_index=True)
                    
                    if diff_result.get("rationale"):
                        st.markdown("---")
                        st.subheader("Optimization Rationale - Why These Changes?")
                        st.info(diff_result.get("rationale"))
                    
                    # Promote button
                    if st.button("Promote Candidate to Production - Make It Live!", type="primary"):
                        result, error = promote_prompt(candidate.get("id"))
                        if error:
                            st.error(f"Error: {error}")
                        else:
                            st.success(f"Success! {result.get('message', 'Promoted successfully')}")
                            st.balloons()
                            st.rerun()
    else:
        st.info("No prompts found")
