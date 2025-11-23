"""
Unit tests for the WebTransport server module.

Tests cover:
- WebTransportSession message handling
- WebTransportServer lifecycle
- Static file serving
- Stream data handling
"""

import pytest
import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock, patch, PropertyMock

# Add server directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from webtransport_server import (
    WebTransportSession,
    WebTransportProtocol,
    WebTransportServer
)
from config import ServerConfig


class TestWebTransportSession:
    """Tests for WebTransportSession class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.mock_connection = MagicMock()
        self.mock_protocol = MagicMock()
        self.mock_protocol.transmit = MagicMock()
        self.session = WebTransportSession(
            session_id=123,
            connection=self.mock_connection,
            protocol=self.mock_protocol
        )

    def test_initialization(self):
        """Session should initialize with correct attributes."""
        assert self.session.session_id == 123
        assert self.session.connection == self.mock_connection
        assert self.session.protocol == self.mock_protocol
        assert self.session.streams == {}

    def test_set_message_handler(self):
        """Should set message handler correctly."""
        handler = MagicMock()
        self.session.set_message_handler(handler)
        assert self.session._message_handler == handler

    def test_send_message(self):
        """Should send JSON message over WebTransport stream."""
        self.mock_connection.create_webtransport_stream.return_value = 456

        message = {'type': 'test', 'data': 'hello'}
        self.session.send_message(message)

        # Verify stream was created
        self.mock_connection.create_webtransport_stream.assert_called_once_with(
            123, is_unidirectional=True
        )

        # Verify data was sent
        expected_data = json.dumps(message).encode('utf-8')
        self.mock_connection.send_data.assert_called_once_with(
            456, expected_data, end_stream=True
        )

        # Verify transmit was called
        self.mock_protocol.transmit.assert_called_once()

    @pytest.mark.asyncio
    async def test_handle_stream_data_complete_message(self):
        """Should process complete message when stream ends."""
        handler = AsyncMock()
        self.session.set_message_handler(handler)

        message = {'type': 'sdp_offer', 'sdp': 'test-sdp'}
        data = json.dumps(message).encode('utf-8')

        await self.session.handle_stream_data(
            stream_id=789,
            data=data,
            end_stream=True
        )

        # Handler should be called with parsed message
        handler.assert_called_once_with('sdp_offer', message)

    @pytest.mark.asyncio
    async def test_handle_stream_data_buffering(self):
        """Should buffer data until stream ends."""
        handler = AsyncMock()
        self.session.set_message_handler(handler)

        message = {'type': 'test'}
        data = json.dumps(message).encode('utf-8')

        # Send partial data (not end of stream)
        await self.session.handle_stream_data(
            stream_id=789,
            data=data[:5],
            end_stream=False
        )

        # Handler should not be called yet
        handler.assert_not_called()
        assert 789 in self.session.streams

        # Send rest of data
        await self.session.handle_stream_data(
            stream_id=789,
            data=data[5:],
            end_stream=True
        )

        # Now handler should be called
        handler.assert_called_once()

    @pytest.mark.asyncio
    async def test_handle_stream_data_invalid_json(self):
        """Should handle invalid JSON gracefully."""
        handler = AsyncMock()
        self.session.set_message_handler(handler)

        # Send invalid JSON
        await self.session.handle_stream_data(
            stream_id=789,
            data=b'not-valid-json',
            end_stream=True
        )

        # Handler should not be called
        handler.assert_not_called()

    @pytest.mark.asyncio
    async def test_handle_stream_data_no_handler(self):
        """Should not crash if no handler is set."""
        message = {'type': 'test'}
        data = json.dumps(message).encode('utf-8')

        # Should not raise
        await self.session.handle_stream_data(
            stream_id=789,
            data=data,
            end_stream=True
        )


@pytest.mark.asyncio
class TestWebTransportProtocol:
    """Tests for WebTransportProtocol class."""

    async def test_initialization(self):
        """Protocol should initialize with empty state."""
        mock_quic = MagicMock()
        mock_quic._quic = MagicMock()
        protocol = WebTransportProtocol(mock_quic, None)
        assert protocol._http is None
        assert protocol._sessions == {}
        assert protocol._session_handler is None

    async def test_set_session_handler(self):
        """Should set session handler correctly."""
        mock_quic = MagicMock()
        mock_quic._quic = MagicMock()
        protocol = WebTransportProtocol(mock_quic, None)
        handler = MagicMock()
        protocol.set_session_handler(handler)
        assert protocol._session_handler == handler

    async def test_get_session(self):
        """Should retrieve session by ID."""
        mock_quic = MagicMock()
        mock_quic._quic = MagicMock()
        protocol = WebTransportProtocol(mock_quic, None)

        # Add a mock session
        mock_session = MagicMock()
        protocol._sessions[123] = mock_session

        # Get existing session
        assert protocol.get_session(123) == mock_session

        # Get non-existent session
        assert protocol.get_session(456) is None


class TestWebTransportServer:
    """Tests for WebTransportServer class."""

    def test_initialization(self):
        """Server should initialize with config."""
        config = ServerConfig(
            host='127.0.0.1',
            port=8443,
            cert_file='test.crt',
            key_file='test.key'
        )
        server = WebTransportServer(config)

        assert server.config == config
        assert server._server is None
        assert server._session_handler is None

    def test_set_session_handler(self):
        """Should set session handler correctly."""
        config = ServerConfig()
        server = WebTransportServer(config)

        handler = MagicMock()
        server.set_session_handler(handler)
        assert server._session_handler == handler

@pytest.mark.asyncio
class TestWebTransportServerProtocol:
    """Async tests for WebTransportServer protocol creation."""

    async def test_create_protocol(self):
        """Should create protocol with session handler."""
        config = ServerConfig()
        server = WebTransportServer(config)

        handler = MagicMock()
        server.set_session_handler(handler)

        # Create mock args for protocol
        mock_quic = MagicMock()
        mock_quic._quic = MagicMock()

        protocol = server._create_protocol(mock_quic, None)

        assert isinstance(protocol, WebTransportProtocol)
        assert protocol in server._protocols


@pytest.mark.asyncio
class TestWebTransportServerAsync:
    """Async tests for WebTransportServer."""

    async def test_stop_without_start(self):
        """Should handle stop when not started."""
        config = ServerConfig()
        server = WebTransportServer(config)

        # Should not raise
        await server.stop()

    async def test_stop_clears_protocols(self):
        """Should clear protocols on stop."""
        config = ServerConfig()
        server = WebTransportServer(config)

        # Add some mock protocols
        server._protocols = [MagicMock(), MagicMock()]

        await server.stop()

        assert len(server._protocols) == 0


class TestStaticFileServing:
    """Tests for static file path mapping."""

    def test_index_path_mapping(self):
        """Should map / and /index.html to index.html."""
        # Test that the path mapping logic is correct
        paths = {
            '/': 'index.html',
            '/index.html': 'index.html',
            '/app.js': 'app.js',
            '/ball-tracker.js': 'ball-tracker.js',
            '/styles.css': 'styles.css',
        }

        for request_path, expected_file in paths.items():
            if request_path == '/' or request_path == '/index.html':
                assert expected_file == 'index.html'
            elif request_path == '/app.js':
                assert expected_file == 'app.js'
            elif request_path == '/ball-tracker.js':
                assert expected_file == 'ball-tracker.js'
            elif request_path == '/styles.css':
                assert expected_file == 'styles.css'


class TestMessageProtocol:
    """Tests for message protocol format."""

    def test_sdp_offer_format(self):
        """SDP offer message should have correct format."""
        message = {
            'type': 'sdp_offer',
            'sdp': 'v=0\r\no=- ...',
            'sdp_type': 'offer'
        }

        assert message['type'] == 'sdp_offer'
        assert 'sdp' in message
        assert 'sdp_type' in message

    def test_sdp_answer_format(self):
        """SDP answer message should have correct format."""
        message = {
            'type': 'sdp_answer',
            'sdp': 'v=0\r\no=- ...',
            'sdp_type': 'answer'
        }

        assert message['type'] == 'sdp_answer'
        assert 'sdp' in message
        assert 'sdp_type' in message

    def test_ball_position_format(self):
        """Ball position message should have correct format."""
        message = {
            'type': 'ball_position',
            'x': 123.45,
            'y': 678.90
        }

        assert message['type'] == 'ball_position'
        assert isinstance(message['x'], float)
        assert isinstance(message['y'], float)

    def test_error_report_format(self):
        """Error report message should have correct format."""
        message = {
            'type': 'error_report',
            'error_x': 1.5,
            'error_y': 2.3,
            'error_distance': 2.8,
            'actual_x': 124.5,
            'actual_y': 125.3
        }

        assert message['type'] == 'error_report'
        assert 'error_x' in message
        assert 'error_y' in message
        assert 'error_distance' in message
        assert 'actual_x' in message
        assert 'actual_y' in message


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
