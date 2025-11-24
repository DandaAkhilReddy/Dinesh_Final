@echo off
REM Generate certificates for WebTransport with serverCertificateHashes support
REM Certificate must be valid for max 14 days for this feature to work

echo Generating WebTransport-compatible certificates...

REM Create certs directory if it doesn't exist
if not exist "certs" mkdir certs

REM Generate EC key (required for serverCertificateHashes)
openssl ecparam -name prime256v1 -genkey -noout -out certs\key.pem

REM Generate certificate valid for 14 days
openssl req -new -x509 -key certs\key.pem -out certs\cert.pem -days 14 -subj "/CN=localhost"

REM Get the certificate hash for client
echo.
echo Certificate generated successfully!
echo.
echo Certificate SHA-256 hash (for client):
openssl x509 -in certs\cert.pem -outform der | openssl dgst -sha256 -binary | openssl base64

echo.
echo Copy the hash above and update client/app.js
echo.
pause
