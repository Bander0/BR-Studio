@echo off
cd /d "%~dp0"
if exist "%~dp0GameTranslatorStudio.exe" (
  start "" "%~dp0GameTranslatorStudio.exe"
  exit /b 0
)
where py >nul 2>&1
if errorlevel 1 (set "PY=python") else (set "PY=py -3")
%PY% -c "import UnityPy; assert UnityPy.__version__ == '1.24.0'" >nul 2>&1
if errorlevel 1 (
  %PY% -m pip install UnityPy==1.24.0
  if errorlevel 1 goto fail
)
%PY% -c "import cryptography" >nul 2>&1
if errorlevel 1 (
  %PY% -m pip install cryptography
  if errorlevel 1 goto fail
)
%PY% -c "import ctranslate2, sentencepiece" >nul 2>&1
if errorlevel 1 (
  %PY% -m pip install ctranslate2==4.8.5 sentencepiece==0.2.1
  if errorlevel 1 goto fail
)
rem Optional NVIDIA CUDA runtime libraries; CPU mode remains available if unavailable.
%PY% -c "import importlib.metadata as m; m.version('nvidia-cublas-cu12'); m.version('nvidia-cuda-runtime-cu12')" >nul 2>&1
if errorlevel 1 (
  %PY% -m pip install nvidia-cublas-cu12==12.9.0.13 nvidia-cuda-runtime-cu12
  if errorlevel 1 echo CUDA libraries unavailable - CPU fallback will be used.
)
%PY% -c "import fontTools, TypeTreeGeneratorAPI, cv2" >nul 2>&1
if errorlevel 1 (
  %PY% -m pip install fonttools==4.60.1 TypeTreeGeneratorAPI==0.0.10 opencv-python==5.1.0.95
  if errorlevel 1 goto fail
)
%PY% studio.py
if errorlevel 1 goto fail
exit /b 0
:fail
pause
exit /b 1
