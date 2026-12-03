@echo off
chcp 65001 >nul
cd /d "%~dp0"
where pythonw >nul 2>nul
if errorlevel 1 (
  echo 没有找到 Python，请先安装 Python 3.10 或更新版本：https://www.python.org/downloads/
  pause
  exit /b 1
)
python -c "import rapidocr_onnxruntime, cv2, PIL, requests" >nul 2>nul
if errorlevel 1 (
  echo 第一次运行，正在安装依赖，请稍等...
  python -m pip install -r requirements.txt
)
start "" pythonw app.py
