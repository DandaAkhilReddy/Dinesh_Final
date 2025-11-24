"""
Simple HTTPS server for serving static files.

This serves the web client over HTTPS (TCP) while the main
WebTransport/WebRTC communication happens over QUIC (UDP).
"""

import asyncio
import ssl
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class HTTPSServer:
    """Simple HTTPS server for static file serving."""

    def __init__(self, host: str, port: int, cert_file: str, key_file: str):
        """
        Initialize the HTTPS server.

        Args:
            host: Host to bind to
            port: Port to bind to
            cert_file: Path to TLS certificate
            key_file: Path to TLS private key
        """
        self.host = host
        self.port = port
        self.cert_file = cert_file
        self.key_file = key_file
        self._server: Optional[asyncio.Server] = None
        self._client_dir = Path(__file__).parent.parent / 'client'

    async def start(self):
        """Start the HTTPS server."""
        # Create SSL context
        ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_context.load_cert_chain(self.cert_file, self.key_file)

        self._server = await asyncio.start_server(
            self._handle_client,
            self.host,
            self.port,
            ssl=ssl_context
        )

        logger.info(f"HTTPS server listening on https://{self.host}:{self.port}")

    async def stop(self):
        """Stop the HTTPS server."""
        if self._server:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
            logger.info("HTTPS server stopped")

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        """Handle an incoming HTTP connection."""
        try:
            # Read request
            request_line = await reader.readline()
            if not request_line:
                return

            # Parse request line
            parts = request_line.decode('utf-8').strip().split(' ')
            if len(parts) < 2:
                return

            method, path = parts[0], parts[1]

            # Read headers (we don't need them, just consume)
            while True:
                line = await reader.readline()
                if line == b'\r\n' or line == b'\n' or not line:
                    break

            # Only handle GET requests
            if method != 'GET':
                await self._send_response(writer, 405, 'text/plain', b'Method Not Allowed')
                return

            # Serve static files
            await self._serve_file(writer, path)

        except Exception as e:
            logger.error(f"Error handling request: {e}")
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def _serve_file(self, writer: asyncio.StreamWriter, path: str):
        """Serve a static file."""
        # Map paths to files
        file_mapping = {
            '/': 'index.html',
            '/index.html': 'index.html',
            '/app.js': 'app.js',
            '/ball-tracker.js': 'ball-tracker.js',
            '/styles.css': 'styles.css',
        }

        content_types = {
            '.html': 'text/html',
            '.js': 'application/javascript',
            '.css': 'text/css',
        }

        filename = file_mapping.get(path)
        if not filename:
            await self._send_response(writer, 404, 'text/plain', b'Not Found')
            return

        file_path = self._client_dir / filename
        if not file_path.exists():
            await self._send_response(writer, 404, 'text/plain', b'Not Found')
            return

        try:
            content = file_path.read_bytes()
            suffix = file_path.suffix
            content_type = content_types.get(suffix, 'application/octet-stream')
            await self._send_response(writer, 200, content_type, content)
        except Exception as e:
            logger.error(f"Error reading file {file_path}: {e}")
            await self._send_response(writer, 500, 'text/plain', b'Internal Server Error')

    async def _send_response(self, writer: asyncio.StreamWriter, status: int, content_type: str, body: bytes):
        """Send an HTTP response."""
        status_messages = {
            200: 'OK',
            404: 'Not Found',
            405: 'Method Not Allowed',
            500: 'Internal Server Error',
        }

        status_msg = status_messages.get(status, 'Unknown')

        response = (
            f"HTTP/1.1 {status} {status_msg}\r\n"
            f"Content-Type: {content_type}\r\n"
            f"Content-Length: {len(body)}\r\n"
            f"Connection: close\r\n"
            f"\r\n"
        ).encode('utf-8')

        writer.write(response + body)
        await writer.drain()
