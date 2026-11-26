@echo off
rem Freeniture: link this folder into FreeCAD (asks first). / Bu klasörü FreeCAD'e bağlar (önce sorar).
chcp 65001 >nul
setlocal
set "PY="
for /d %%D in ("%ProgramFiles%\FreeCAD*") do if exist "%%D\bin\python.exe" set "PY=%%D\bin\python.exe"
if not defined PY for /d %%D in ("%LOCALAPPDATA%\Programs\FreeCAD*") do if exist "%%D\bin\python.exe" set "PY=%%D\bin\python.exe"
if not defined PY (
  echo FreeCAD was not found. Install FreeCAD 1.0 or newer from https://www.freecad.org
  echo FreeCAD bulunamadi. FreeCAD 1.0 veya yenisini https://www.freecad.org adresinden kurun.
  pause
  exit /b 1
)
"%PY%" "%~dp0tools\install.py" %*
pause
