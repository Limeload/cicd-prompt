#!/bin/bash

# Run the Streamlit dashboard

# Activate virtual environment if it exists
if [ -d "venv" ]; then
    source venv/bin/activate
fi

# Run the Streamlit dashboard
streamlit run dashboard.py --server.port 8501 --server.address 0.0.0.0

