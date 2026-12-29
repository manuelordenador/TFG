@echo off
REM Uso, con el entorno virtual activado: .\make.bat [all^|html^|markdown^|clean]
setlocal
pushd %~dp0

set OBJETIVO=%1
if "%OBJETIVO%"=="" set OBJETIVO=all

if "%OBJETIVO%"=="all" (
    python -m sphinx -M html . _build || goto fin
    python -m sphinx -M markdown . _build
    goto fin
)

python -m sphinx -M %OBJETIVO% . _build || goto fin
if "%OBJETIVO%"=="clean" if exist api rmdir /s /q api

:fin
set CODIGO=%ERRORLEVEL%
popd
exit /b %CODIGO%
