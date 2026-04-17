@echo off
setlocal

cd /d "%~dp0"

echo.
echo =====================================
echo   Book Pipeline - Verificacao
echo =====================================
echo.

if not exist "pipeline.ps1" (
    echo [ERRO] Arquivo pipeline.ps1 nao encontrado.
    goto :fail
)

where pwsh >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set "PS_CMD=pwsh"
    goto :ps_ok
)

where powershell >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set "PS_CMD=powershell"
    goto :ps_ok
)

echo [ERRO] Nem pwsh nem powershell foram encontrados no PATH.
goto :fail

:ps_ok
echo [OK] PowerShell encontrado: %PS_CMD%

where python >nul 2>nul
if not %ERRORLEVEL% EQU 0 (
    echo [ERRO] Python nao encontrado no PATH.
    echo Sugestao:
    echo winget install Python.Python.3.12
    goto :fail
)

echo [OK] Python encontrado:
python --version

echo.
echo [INFO] Iniciando pipeline...
%PS_CMD% -NoProfile -ExecutionPolicy Bypass -Command "& '%~dp0pipeline.ps1'"

if not %ERRORLEVEL% EQU 0 (
    echo [ERRO] O pipeline retornou erro.
    goto :fail
)

echo.
echo [OK] Execucao finalizada com sucesso.
goto :end

:fail
echo.
echo [ERRO] Execucao interrompida.
pause
exit /b 1

:end
endlocal
exit /b 0