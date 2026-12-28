@echo off
rem Vector Drift - build and serve the browser version locally.
rem For the public URL, see .github/workflows/deploy-web.yml and README.md.
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
where python >nul 2>nul || (echo Python 3 is required to build the web version. & pause & exit /b 1)
python -c "import pygbag" 2>nul || python -m pip install pygbag || (echo Could not install pygbag. & pause & exit /b 1)
python tools/build_web.py --serve
