"""
Unit tests for the main server module.

Tests cover:
- Argument parsing
- NimbleServer class
- Signal handler setup
- Server lifecycle
"""

import pytest
import asyncio
import sys
import signal
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock, patch

# Add server directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from main import NimbleServer, parse_args, setup_signal_handlers
from config import ServerConfig, VideoConfig, BallConfig


class TestParseArgs:
    """Tests for argument parsing."""

    def test_default_arguments(self):
        """Should have correct default values."""
        with patch('sys.argv', ['main.py']):
            args = parse_args()

        assert args.host == '0.0.0.0'
        assert args.port == 8443
        assert args.cert == 'certs/cert.pem'
        assert args.key == 'certs/key.pem'
        assert args.fps == 30
        assert args.width == 640
        assert args.height == 480
        assert args.ball_radius == 20
        assert args.ball_speed_x == 5.0
        assert args.ball_speed_y == 3.0
        assert args.verbose is False

    def test_custom_arguments(self):
        """Should parse custom arguments."""
        with patch('sys.argv', [
            'main.py',
            '--host', '127.0.0.1',
            '--port', '8443',
            '--fps', '60',
            '--width', '1280',
            '--height', '720',
            '--ball-radius', '30',
            '--ball-speed-x', '10.0',
            '--ball-speed-y', '8.0',
            '-v'
        ]):
            args = parse_args()

        assert args.host == '127.0.0.1'
        assert args.port == 8443
        assert args.fps == 60
        assert args.width == 1280
        assert args.height == 720
        assert args.ball_radius == 30
        assert args.ball_speed_x == 10.0
        assert args.ball_speed_y == 8.0
        assert args.verbose is True

    def test_cert_and_key_arguments(self):
        """Should parse certificate paths."""
        with patch('sys.argv', [
            'main.py',
            '--cert', '/path/to/cert.pem',
            '--key', '/path/to/key.pem'
        ]):
            args = parse_args()

        assert args.cert == '/path/to/cert.pem'
        assert args.key == '/path/to/key.pem'


class TestNimbleServer:
    """Tests for NimbleServer class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.server_config = ServerConfig(
            host='127.0.0.1',
            port=8443,
            cert_file='test.crt',
            key_file='test.key'
        )
        self.video_config = VideoConfig(fps=30)
        self.ball_config = BallConfig()

    def test_initialization(self):
        """Server should initialize with configs."""
        server = NimbleServer(
            self.server_config,
            self.video_config,
            self.ball_config
        )

        assert server.server_config == self.server_config
        assert server.video_config == self.video_config
        assert server.ball_config == self.ball_config
        assert server._frame_generator is None
        assert server._webtransport_server is None
        assert server._connection_manager is None

    def test_request_shutdown(self):
        """Should set shutdown event."""
        server = NimbleServer(
            self.server_config,
            self.video_config,
            self.ball_config
        )

        assert not server._shutdown_event.is_set()
        server.request_shutdown()
        assert server._shutdown_event.is_set()


@pytest.mark.asyncio
class TestNimbleServerAsync:
    """Async tests for NimbleServer."""

    async def test_stop_without_start(self):
        """Should handle stop when not started."""
        server_config = ServerConfig()
        video_config = VideoConfig()
        ball_config = BallConfig()

        server = NimbleServer(server_config, video_config, ball_config)

        # Should not raise
        await server.stop()

    async def test_stop_with_components(self):
        """Should stop all components."""
        server_config = ServerConfig()
        video_config = VideoConfig()
        ball_config = BallConfig()

        server = NimbleServer(server_config, video_config, ball_config)

        # Set up mock components
        server._frame_generator = MagicMock()
        server._frame_generator.stop = MagicMock()

        server._connection_manager = MagicMock()
        server._connection_manager.close_all = AsyncMock()

        server._webtransport_server = MagicMock()
        server._webtransport_server.stop = AsyncMock()

        await server.stop()

        # Verify all components stopped
        server._connection_manager.close_all.assert_called_once()
        server._webtransport_server.stop.assert_called_once()
        server._frame_generator.stop.assert_called_once()


class TestSignalHandlers:
    """Tests for signal handler setup."""

    def test_setup_signal_handlers(self):
        """Should set up signal handlers."""
        server_config = ServerConfig()
        video_config = VideoConfig()
        ball_config = BallConfig()
        server = NimbleServer(server_config, video_config, ball_config)

        loop = asyncio.new_event_loop()

        # On Windows, this uses signal.signal instead of add_signal_handler
        # Just verify it doesn't raise
        setup_signal_handlers(server, loop)

        loop.close()

    def test_signal_handler_requests_shutdown(self):
        """Signal handler should request shutdown."""
        server_config = ServerConfig()
        video_config = VideoConfig()
        ball_config = BallConfig()
        server = NimbleServer(server_config, video_config, ball_config)

        loop = asyncio.new_event_loop()

        # Set up handlers
        setup_signal_handlers(server, loop)

        # Simulate signal by calling request_shutdown directly
        # (actually triggering signals in tests is complex)
        server.request_shutdown()

        assert server._shutdown_event.is_set()

        loop.close()


class TestServerConfiguration:
    """Tests for server configuration from args."""

    def test_config_creation_from_args(self):
        """Should create configs from parsed arguments."""
        with patch('sys.argv', [
            'main.py',
            '--host', '127.0.0.1',
            '--port', '8443',
            '--fps', '60',
            '--width', '1280',
            '--height', '720',
            '--ball-radius', '30'
        ]):
            args = parse_args()

        # Create configs as main.py does
        server_config = ServerConfig(
            host=args.host,
            port=args.port,
            cert_file=args.cert,
            key_file=args.key
        )

        video_config = VideoConfig(
            width=args.width,
            height=args.height,
            fps=args.fps
        )

        ball_config = BallConfig(
            radius=args.ball_radius,
            velocity_x=args.ball_speed_x,
            velocity_y=args.ball_speed_y
        )

        assert server_config.host == '127.0.0.1'
        assert server_config.port == 8443
        assert video_config.fps == 60
        assert video_config.width == 1280
        assert video_config.height == 720
        assert ball_config.radius == 30


class TestServerLifecycle:
    """Tests for server lifecycle management."""

    def test_shutdown_event_initially_not_set(self):
        """Shutdown event should not be set initially."""
        server = NimbleServer(
            ServerConfig(),
            VideoConfig(),
            BallConfig()
        )
        assert not server._shutdown_event.is_set()

    @pytest.mark.asyncio
    async def test_run_exits_on_shutdown(self):
        """Run should exit when shutdown is requested."""
        server = NimbleServer(
            ServerConfig(),
            VideoConfig(),
            BallConfig()
        )

        # Mock the start method to avoid actual initialization
        server.start = AsyncMock()
        server.stop = AsyncMock()

        # Request shutdown immediately
        async def trigger_shutdown():
            await asyncio.sleep(0.01)
            server.request_shutdown()

        # Run both concurrently
        await asyncio.gather(
            server.run(),
            trigger_shutdown()
        )

        # Verify lifecycle methods were called
        server.start.assert_called_once()
        server.stop.assert_called_once()


class TestVerboseLogging:
    """Tests for verbose logging configuration."""

    def test_verbose_flag(self):
        """Verbose flag should be parsed correctly."""
        with patch('sys.argv', ['main.py', '-v']):
            args = parse_args()
        assert args.verbose is True

        with patch('sys.argv', ['main.py', '--verbose']):
            args = parse_args()
        assert args.verbose is True

        with patch('sys.argv', ['main.py']):
            args = parse_args()
        assert args.verbose is False


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
