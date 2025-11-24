@echo off
REM Generate self-signed TLS certificates for WebTransport
REM
REM Usage: scripts\generate_certs.bat
REM
REM Requires OpenSSL to be installed and in PATH

setlocal

set SCRIPT_DIR=%~dp0
set PROJECT_DIR=%SCRIPT_DIR%..
set CERTS_DIR=%PROJECT_DIR%\certs

REM Create certs directory
if not exist "%CERTS_DIR%" mkdir "%CERTS_DIR%"

echo Generating TLS certificates...

REM Generate certificate
openssl req -x509 -newkey rsa:4096 ^
    -keyout "%CERTS_DIR%\key.pem" ^
    -out "%CERTS_DIR%\cert.pem" ^
    -days 365 ^
    -nodes ^
    -subj "/CN=localhost/O=Nimble Challenge/C=US"

if errorlevel 1 (
    echo.
    echo ERROR: Certificate generation failed.
    echo Make sure OpenSSL is installed and in your PATH.
    echo.
    echo You can install OpenSSL via:
    echo   - winget install OpenSSL
    echo   - choco install openssl
    echo   - Or download from https://slproweb.com/products/Win32OpenSSL.html
    exit /b 1
)

echo.
echo Certificates generated successfully!
echo   - Certificate: %CERTS_DIR%\cert.pem
echo   - Private Key: %CERTS_DIR%\key.pem
echo.
echo IMPORTANT: You need to trust the certificate in your browser.
echo.
echo For Chrome/Edge:
echo   1. Navigate to https://localhost:8443
echo   2. Click 'Advanced' -^> 'Proceed to localhost (unsafe)'
echo.

endlocal
