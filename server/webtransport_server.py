"""
WebTransport server implementation using aioquic.

Design Decision: Using aioquic for WebTransport because it's the most mature
Python implementation of QUIC/HTTP3. WebTransport provides low-latency,
multiplexed communication which is ideal for real-time signaling alongside
WebRTC media streams.
"""

import asyncio
import json
import logging
from typing import Dict, Optional, Callable, Any
from pathlib import Path

from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.asyncio.server import QuicServer
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import (
    QuicEvent,
    StreamDataReceived,
    DatagramFrameReceived,
)
from aioquic.h3.connection import H3_ALPN, H3Connection
from aioquic.h3.events import (
    H3Event,
    HeadersReceived,
    WebTransportStreamDataReceived,
    DatagramReceived,
)

from config import ServerConfig

logger = logging.getLogger(__name__)


class WebTransportSession:
    """
    Represents a single WebTransport session with a client.

    Manages bidirectional streams and message handling for one client connection.
    """

    def __init__(self, session_id: int, connection: H3Connection, protocol: 'WebTransportProtocol'):
        """
        Initialize a WebTransport session.

        Args:
            session_id: The HTTP/3 stream ID for this session
            connection: The H3 connection
            protocol: The protocol handler
        """
        self.session_id = session_id
        self.connection = connection
        self.protocol = protocol
        self.streams: Dict[int, bytes] = {}  # stream_id -> buffer
        self._message_handler: Optional[Callable] = None

    def set_message_handler(self, handler: Callable[[str, dict], Any]):
        """
        Set the handler for incoming messages.

        Args:
            handler: Async function(message_type, data) to handle messages
        """
        self._message_handler = handler

    async def handle_stream_data(self, stream_id: int, data: bytes, end_stream: bool):
        """
        Handle incoming data on a stream.

        Args:
            stream_id: The stream ID
            data: Received data
            end_stream: Whether this is the end of the stream
        """
        # Buffer the data
        if stream_id not in self.streams:
            self.streams[stream_id] = b""
        self.streams[stream_id] += data

        if end_stream:
            # Process complete message
            message_data = self.streams.pop(stream_id)
            try:
                message = json.loads(message_data.decode('utf-8'))
                msg_type = message.get('type', 'unknown')
                logger.debug(f"Received message type: {msg_type}")

                if self._message_handler:
                    await self._message_handler(msg_type, message)

            except json.JSONDecodeError as e:
                logger.error(f"Failed to decode message: {e}")

    def send_message(self, message: dict):
        """
        Send a message to the client over a new unidirectional stream.

        Args:
            message: Dictionary to send as JSON
        """
        try:
            data = json.dumps(message).encode('utf-8')

            # Create the WebTransport stream
            stream_id = self.connection.create_webtransport_stream(
                self.session_id, is_unidirectional=True
            )

            # Transmit to establish the stream first
            self.protocol.transmit()

            # Now send the data using the underlying QUIC connection
            # (H3Connection.send_data is for HTTP/3 streams, not WebTransport streams)
            self.connection._quic.send_stream_data(stream_id, data, end_stream=True)
            self.protocol.transmit()

            logger.debug(f"Sent message on stream {stream_id}")
        except Exception as e:
            logger.error(f"Error sending message: {e}")

    def send_on_stream(self, stream_id: int, message: dict, end_stream: bool = True):
        """
        Send a response on an existing stream.

        Args:
            stream_id: The stream to respond on
            message: Dictionary to send as JSON
            end_stream: Whether to close the stream after sending
        """
        data = json.dumps(message).encode('utf-8')
        # Create response stream
        response_stream = self.connection.create_webtransport_stream(
            self.session_id, is_unidirectional=True
        )
        # Use QUIC send_stream_data for WebTransport streams
        self.protocol.transmit()  # Establish stream first
        self.connection._quic.send_stream_data(response_stream, data, end_stream=end_stream)
        self.protocol.transmit()


class WebTransportProtocol(QuicConnectionProtocol):
    """
    Protocol handler for WebTransport connections.

    Handles HTTP/3 connection setup and WebTransport session management.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._http: Optional[H3Connection] = None
        self._sessions: Dict[int, WebTransportSession] = {}
        self._session_handler: Optional[Callable] = None

    def set_session_handler(self, handler: Callable[[WebTransportSession], Any]):
        """
        Set handler for new WebTransport sessions.

        Args:
            handler: Async function(session) called when a new session is established
        """
        self._session_handler = handler

    def quic_event_received(self, event: QuicEvent):
        """Handle QUIC events."""
        if self._http is None:
            self._http = H3Connection(self._quic, enable_webtransport=True)

        for h3_event in self._http.handle_event(event):
            self._h3_event_received(h3_event)

    def _h3_event_received(self, event: H3Event):
        """Handle HTTP/3 events."""
        if isinstance(event, HeadersReceived):
            self._handle_headers(event)
        elif isinstance(event, WebTransportStreamDataReceived):
            self._handle_webtransport_stream_data(event)
        elif isinstance(event, DatagramReceived):
            self._handle_datagram(event)

    def _handle_headers(self, event: HeadersReceived):
        """Handle incoming HTTP/3 headers (connection setup)."""
        headers = dict(event.headers)

        # Check for WebTransport CONNECT request
        if headers.get(b':method') == b'CONNECT' and headers.get(b':protocol') == b'webtransport':
            # Accept the WebTransport session
            self._http.send_headers(
                stream_id=event.stream_id,
                headers=[(b':status', b'200')],
            )
            self.transmit()

            # Create session
            session = WebTransportSession(event.stream_id, self._http, self)
            self._sessions[event.stream_id] = session

            logger.info(f"WebTransport session established: {event.stream_id}")

            # Notify handler
            if self._session_handler:
                asyncio.create_task(self._session_handler(session))

        elif headers.get(b':method') == b'GET':
            # Serve static files for web client
            path = headers.get(b':path', b'/').decode('utf-8')
            asyncio.create_task(self._serve_static(event.stream_id, path))

    async def _serve_static(self, stream_id: int, path: str):
        """
        Serve static files for the web client.

        Args:
            stream_id: HTTP/3 stream ID
            path: Request path
        """
        # Map paths to files
        if path == '/' or path == '/index.html':
            file_path = Path(__file__).parent.parent / 'client' / 'index.html'
            content_type = 'text/html'
        elif path == '/app.js':
            file_path = Path(__file__).parent.parent / 'client' / 'app.js'
            content_type = 'application/javascript'
        elif path == '/ball-tracker.js':
            file_path = Path(__file__).parent.parent / 'client' / 'ball-tracker.js'
            content_type = 'application/javascript'
        elif path == '/styles.css':
            file_path = Path(__file__).parent.parent / 'client' / 'styles.css'
            content_type = 'text/css'
        else:
            # 404
            self._http.send_headers(
                stream_id=stream_id,
                headers=[(b':status', b'404')],
            )
            self._http.send_data(stream_id, b'Not Found', end_stream=True)
            self.transmit()
            return

        try:
            content = file_path.read_bytes()
            self._http.send_headers(
                stream_id=stream_id,
                headers=[
                    (b':status', b'200'),
                    (b'content-type', content_type.encode()),
                    (b'content-length', str(len(content)).encode()),
                ],
            )
            self._http.send_data(stream_id, content, end_stream=True)
        except FileNotFoundError:
            self._http.send_headers(
                stream_id=stream_id,
                headers=[(b':status', b'404')],
            )
            self._http.send_data(stream_id, b'Not Found', end_stream=True)

        self.transmit()

    def _handle_webtransport_stream_data(self, event: WebTransportStreamDataReceived):
        """Handle incoming WebTransport stream data."""
        session = self._sessions.get(event.session_id)
        if session:
            asyncio.create_task(
                session.handle_stream_data(
                    event.stream_id,
                    event.data,
                    event.stream_ended
                )
            )

    def _handle_datagram(self, event: DatagramReceived):
        """Handle incoming datagrams."""
        # We primarily use streams, but datagrams could be used for
        # low-latency position updates if needed
        pass

    def get_session(self, session_id: int) -> Optional[WebTransportSession]:
        """Get a session by ID."""
        return self._sessions.get(session_id)


class WebTransportServer:
    """
    WebTransport server wrapper for easier management.

    Provides a simple interface to start/stop the server and handle sessions.
    """

    def __init__(self, config: ServerConfig):
        """
        Initialize the WebTransport server.

        Args:
            config: Server configuration
        """
        self.config = config
        self._server: Optional[QuicServer] = None
        self._session_handler: Optional[Callable] = None
        self._protocols: list = []

    def set_session_handler(self, handler: Callable[[WebTransportSession], Any]):
        """
        Set handler for new WebTransport sessions.

        Args:
            handler: Async function(session) called for new sessions
        """
        self._session_handler = handler

    def _create_protocol(self, *args, **kwargs) -> WebTransportProtocol:
        """Create a new protocol instance for a connection."""
        protocol = WebTransportProtocol(*args, **kwargs)
        if self._session_handler:
            protocol.set_session_handler(self._session_handler)
        self._protocols.append(protocol)
        return protocol

    async def start(self):
        """Start the WebTransport server."""
        # Configure QUIC
        configuration = QuicConfiguration(
            alpn_protocols=H3_ALPN,
            is_client=False,
            max_datagram_frame_size=65536,
        )

        # Load certificates
        configuration.load_cert_chain(
            self.config.cert_file,
            self.config.key_file
        )

        logger.info(f"Starting WebTransport server on {self.config.host}:{self.config.port}")

        self._server = await serve(
            host=self.config.host,
            port=self.config.port,
            configuration=configuration,
            create_protocol=self._create_protocol,
        )

    async def stop(self):
        """Stop the WebTransport server gracefully."""
        if self._server:
            self._server.close()
            self._server = None
        self._protocols.clear()
        logger.info("WebTransport server stopped")

    async def wait_closed(self):
        """Wait for the server to close."""
        if self._server:
            await self._server.wait_closed()
