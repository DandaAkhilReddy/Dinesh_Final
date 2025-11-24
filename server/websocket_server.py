"""
WebSocket server for signaling.

Replaces WebTransport with WebSocket for signaling to bypass
QUIC certificate strictness issues. WebSocket uses regular HTTPS/TLS
which Chrome handles more gracefully with self-signed certs.
"""

import asyncio
import json
import logging
import ssl
from pathlib import Path
from typing import Dict, Optional, Callable, Any

from aiohttp import web

logger = logging.getLogger(__name__)


class WebSocketSession:
    """
    Represents a single WebSocket session with a client.

    Provides the same interface as WebTransportSession for compatibility
    with the existing WebRTC handler.
    """

    def __init__(self, session_id: int, ws: web.WebSocketResponse):
        """
        Initialize a WebSocket session.

        Args:
            session_id: Unique session identifier
            ws: The aiohttp WebSocket response object
        """
        self.session_id = session_id
        self.ws = ws
        self._message_handler: Optional[Callable] = None

    def set_message_handler(self, handler: Callable[[str, dict], Any]):
        """
        Set the handler for incoming messages.

        Args:
            handler: Async function(message_type, data) to handle messages
        """
        self._message_handler = handler

    async def handle_message(self, data: str):
        """
        Handle an incoming message.

        Args:
            data: JSON string message
        """
        try:
            message = json.loads(data)
            msg_type = message.get('type', 'unknown')
            logger.debug(f"Received message type: {msg_type}")

            if self._message_handler:
                await self._message_handler(msg_type, message)

        except json.JSONDecodeError as e:
            logger.error(f"Failed to decode message: {e}")

    def send_message(self, message: dict):
        """
        Send a message to the client.

        Args:
            message: Dictionary to send as JSON
        """
        try:
            data = json.dumps(message)
            asyncio.create_task(self.ws.send_str(data))
            logger.debug(f"Sent message type: {message.get('type', 'unknown')}")
        except Exception as e:
            logger.error(f"Error sending message: {e}")


class WebSocketServer:
    """
    WebSocket server for signaling.

    Provides HTTPS static file serving and WebSocket connections
    for WebRTC signaling.
    """

    def __init__(self, host: str, port: int, cert_file: str, key_file: str):
        """
        Initialize the WebSocket server.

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

        self._app: Optional[web.Application] = None
        self._runner: Optional[web.AppRunner] = None
        self._session_handler: Optional[Callable] = None
        self._sessions: Dict[int, WebSocketSession] = {}
        self._next_session_id = 1
        self._client_dir = Path(__file__).parent.parent / 'client'

    def set_session_handler(self, handler: Callable[[WebSocketSession], Any]):
        """
        Set handler for new WebSocket sessions.

        Args:
            handler: Async function(session) called for new sessions
        """
        self._session_handler = handler

    async def start(self):
        """Start the WebSocket server."""
        # Create aiohttp application
        self._app = web.Application()

        # Add routes
        self._app.router.add_get('/ws', self._handle_websocket)
        self._app.router.add_get('/', self._serve_index)
        self._app.router.add_get('/index.html', self._serve_index)
        self._app.router.add_get('/app.js', self._serve_static)
        self._app.router.add_get('/ball-tracker.js', self._serve_static)
        self._app.router.add_get('/styles.css', self._serve_static)

        # Create SSL context
        ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_context.load_cert_chain(self.cert_file, self.key_file)

        # Start server
        self._runner = web.AppRunner(self._app)
        await self._runner.setup()

        site = web.TCPSite(
            self._runner,
            self.host,
            self.port,
            ssl_context=ssl_context
        )
        await site.start()

        logger.info(f"WebSocket server listening on https://{self.host}:{self.port}")

    async def stop(self):
        """Stop the WebSocket server."""
        # Close all sessions
        for session in list(self._sessions.values()):
            try:
                await session.ws.close()
            except Exception:
                pass
        self._sessions.clear()

        if self._runner:
            await self._runner.cleanup()
            self._runner = None

        logger.info("WebSocket server stopped")

    async def _handle_websocket(self, request: web.Request) -> web.WebSocketResponse:
        """Handle WebSocket connection."""
        ws = web.WebSocketResponse()
        await ws.prepare(request)

        # Create session
        session_id = self._next_session_id
        self._next_session_id += 1

        session = WebSocketSession(session_id, ws)
        self._sessions[session_id] = session

        logger.info(f"WebSocket session established: {session_id}")

        # Notify handler
        if self._session_handler:
            await self._session_handler(session)

        try:
            # Handle incoming messages
            async for msg in ws:
                if msg.type == web.WSMsgType.TEXT:
                    await session.handle_message(msg.data)
                elif msg.type == web.WSMsgType.ERROR:
                    logger.error(f"WebSocket error: {ws.exception()}")
                    break

        except Exception as e:
            logger.error(f"WebSocket error: {e}")
        finally:
            # Clean up session
            self._sessions.pop(session_id, None)
            logger.info(f"WebSocket session closed: {session_id}")

        return ws

    async def _serve_index(self, request: web.Request) -> web.Response:
        """Serve index.html."""
        file_path = self._client_dir / 'index.html'
        if file_path.exists():
            return web.Response(
                body=file_path.read_bytes(),
                content_type='text/html'
            )
        return web.Response(status=404, text='Not Found')

    async def _serve_static(self, request: web.Request) -> web.Response:
        """Serve static files."""
        # Get filename from path
        filename = request.path.lstrip('/')
        file_path = self._client_dir / filename

        if not file_path.exists():
            return web.Response(status=404, text='Not Found')

        # Determine content type
        content_types = {
            '.html': 'text/html',
            '.js': 'application/javascript',
            '.css': 'text/css',
        }
        content_type = content_types.get(file_path.suffix, 'application/octet-stream')

        return web.Response(
            body=file_path.read_bytes(),
            content_type=content_type
        )

    def get_session(self, session_id: int) -> Optional[WebSocketSession]:
        """Get a session by ID."""
        return self._sessions.get(session_id)
