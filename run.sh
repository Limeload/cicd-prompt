#!/bin/bash

# Run the CI/CD for Prompts system
# Usage: ./run.sh [api|dashboard]
# Default: dashboard

# Activate virtual environment if it exists
if [ -d "venv" ]; then
    source venv/bin/activate
fi

# Determine what to run (default: dashboard)
TARGET="${1:-dashboard}"

if [ "$TARGET" = "api" ]; then
    # Run the FastAPI server
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
else
    # Run the Streamlit dashboard
    streamlit run dashboard.py --server.port 8501 --server.address 0.0.0.0
fi

