@echo off
REM Launch Chrome with WebTransport/QUIC flags for localhost development
REM This bypasses certificate trust issues with self-signed certs

SET SPKI_HASH=YSb/zKmuIilHefquayBcLOsDw8AamVN7PRlkBEjs/as=
SET URL=https://localhost:8443

echo Launching Chrome with WebTransport flags...
echo SPKI Hash: %SPKI_HASH%
echo URL: %URL%
echo.

REM Try common Chrome locations
IF EXIST "C:\Program Files\Google\Chrome\Application\chrome.exe" (
    "C:\Program Files\Google\Chrome\Application\chrome.exe" --origin-to-force-quic-on=localhost:8443 --ignore-certificate-errors-spki-list=%SPKI_HASH% %URL%
) ELSE IF EXIST "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" (
    "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" --origin-to-force-quic-on=localhost:8443 --ignore-certificate-errors-spki-list=%SPKI_HASH% %URL%
) ELSE IF EXIST "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" (
    "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" --origin-to-force-quic-on=localhost:8443 --ignore-certificate-errors-spki-list=%SPKI_HASH% %URL%
) ELSE (
    echo Chrome not found in standard locations.
    echo Please run manually:
    echo chrome.exe --origin-to-force-quic-on=localhost:8443 --ignore-certificate-errors-spki-list=%SPKI_HASH% %URL%
)
