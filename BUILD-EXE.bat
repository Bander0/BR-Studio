@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (set "PY=python") else (set "PY=py -3")
%PY% -c "import tkinter; print('Python and Tkinter available')"
if errorlevel 1 goto fail
%PY% -c "import UnityPy; assert UnityPy.__version__ == '1.29.0'" >nul 2>&1
if errorlevel 1 (
  %PY% -m pip install UnityPy==1.29.0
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
%PY% -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
  %PY% -m pip install pyinstaller
  if errorlevel 1 goto fail
)
%PY% -c "import fontTools, TypeTreeGeneratorAPI, cv2" >nul 2>&1
if errorlevel 1 (
  %PY% -m pip install fonttools==4.60.1 TypeTreeGeneratorAPI==0.0.10 opencv-python==5.1.0.95
  if errorlevel 1 goto fail
)
%PY% -m PyInstaller --noconfirm --clean BRStudio-1.32.spec
if errorlevel 1 goto fail
if not exist "%~dp0dist\BRStudio-1.32.exe" goto fail
copy /y "%~dp0dist\BRStudio-1.32.exe" "%~dp0BRStudio-1.32.exe" >nul
if errorlevel 1 goto fail
echo Built: %~dp0BRStudio-1.32.exe
start "" "%~dp0BRStudio-1.32.exe"
exit /b 0
:fail
echo Build failed. Check the output above. Python with Tkinter and internet for first-time PyInstaller installation are required.
pause
exit /b 1
