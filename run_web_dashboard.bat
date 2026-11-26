@echo off
title AI Cold-Chain Intelligent Web Dashboard
cd /d "%~dp0"
echo ========================================================
echo   Starting AI Cold-Chain Web Dashboard (Streamlit)
echo ========================================================
echo.
echo Opening interactive dashboard in your browser...
echo.
python -m streamlit run app.py
pause
