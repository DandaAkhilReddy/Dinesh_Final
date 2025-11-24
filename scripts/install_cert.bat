@echo off
REM Install the self-signed certificate into Windows Trusted Root CA store
REM This script must be run as Administrator

echo Installing certificate into Windows Trusted Root CA store...
echo.

SET CERT_PATH=c:\Users\akhil\OneDrive\Documents\Dinesh\nimble-challenge\certs\cert.pem

REM Check if running as admin
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo ERROR: This script must be run as Administrator!
    echo.
    echo Right-click on this script and select "Run as administrator"
    echo Or open an elevated Command Prompt and run:
    echo   certutil -addstore -f "ROOT" "%CERT_PATH%"
    echo.
    pause
    exit /b 1
)

REM Install the certificate
certutil -addstore -f "ROOT" "%CERT_PATH%"

if %errorLevel% equ 0 (
    echo.
    echo SUCCESS: Certificate installed!
    echo.
    echo Now:
    echo 1. Close ALL Chrome windows completely
    echo 2. Open Chrome and go to https://localhost:8443
    echo 3. Click Connect - it should work without certificate errors
) else (
    echo.
    echo ERROR: Failed to install certificate
    echo Error code: %errorLevel%
)

echo.
pause
