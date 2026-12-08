@echo off
setlocal
set "PROJECT_ROOT=%~dp0"
set "VENV_PY=%PROJECT_ROOT%..\.venv\Scripts\python.exe"

if exist "%VENV_PY%" (
    set "PY_EXE=%VENV_PY%"
) else (
    set "PY_EXE=python"
)

echo Starting Cloud Retail Data Platform Dashboard on http://localhost:8501 ...
"%PY_EXE%" -m streamlit run "%PROJECT_ROOT%dashboard\app.py" --server.port 8501 --server.headless true
