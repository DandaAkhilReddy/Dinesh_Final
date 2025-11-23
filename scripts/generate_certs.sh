#!/bin/bash
# Generate self-signed TLS certificates for WebTransport
#
# Usage: ./scripts/generate_certs.sh
#
# This creates certificates valid for localhost development.
# For production, use proper CA-signed certificates.

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
CERTS_DIR="$PROJECT_DIR/certs"

# Create certs directory if it doesn't exist
mkdir -p "$CERTS_DIR"

echo "Generating TLS certificates..."

# Generate private key and certificate
openssl req -x509 -newkey rsa:4096 \
    -keyout "$CERTS_DIR/key.pem" \
    -out "$CERTS_DIR/cert.pem" \
    -days 365 \
    -nodes \
    -subj "/CN=localhost/O=Nimble Challenge/C=US" \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"

echo ""
echo "Certificates generated successfully!"
echo "  - Certificate: $CERTS_DIR/cert.pem"
echo "  - Private Key: $CERTS_DIR/key.pem"
echo ""
echo "IMPORTANT: You need to trust the certificate in your browser."
echo ""
echo "For Chrome/Edge:"
echo "  1. Navigate to https://localhost:4433"
echo "  2. Click 'Advanced' -> 'Proceed to localhost (unsafe)'"
echo ""
echo "Or import the certificate to your system's trusted store."
