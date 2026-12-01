$ErrorActionPreference = "Stop"
cd $PSScriptRoot
& ".\.venv\Scripts\Activate.ps1"
streamlit run ui/streamlit_app.py --server.port 8501
