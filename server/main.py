"""
Main entry point for the Nimble WebRTC/WebSocket server.

This module initializes all components and handles graceful shutdown
on SIGINT/SIGTERM signals.

Design Decision: Using asyncio for the event loop because all our I/O
operations (WebSocket, WebRTC) are async. Signal handling is done
at the asyncio level for proper async cleanup.

Note: WebSocket is used for signaling instead of WebTransport to bypass
QUIC certificate strictness issues with self-signed certs.
"""

import argparse
import asyncio
import logging
import signal
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from config import load_config_from_env, ServerConfig, VideoConfig, BallConfig
from frame_generator import FrameGeneratorProcess
from websocket_server import WebSocketServer
from webrtc_handler import ConnectionManager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class NimbleServer:
    """
    Main server class that orchestrates all components.

    Manages the lifecycle of:
    - Frame generator process
    - WebSocket server (for signaling)
    - WebRTC connection manager
    """

    def __init__(
        self,
        server_config: ServerConfig,
        video_config: VideoConfig,
        ball_config: BallConfig
    ):
        """
        Initialize the Nimble server.

        Args:
            server_config: Server network configuration
            video_config: Video stream configuration
            ball_config: Ball animation configuration
        """
        self.server_config = server_config
        self.video_config = video_config
        self.ball_config = ball_config

        # Components
        self._frame_generator: FrameGeneratorProcess = None
        self._websocket_server: WebSocketServer = None
        self._connection_manager: ConnectionManager = None

        # Shutdown event
        self._shutdown_event = asyncio.Event()

    async def start(self):
        """Start all server components."""
        logger.info("Starting Nimble Server...")

        # Start frame generator
        logger.info("Starting frame generator...")
        self._frame_generator = FrameGeneratorProcess(
            self.video_config,
            self.ball_config
        )
        self._frame_generator.start()

        # Initialize connection manager
        self._connection_manager = ConnectionManager(
            self.video_config,
            self.ball_config
        )
        self._connection_manager.set_frame_generator(self._frame_generator)

        # Start WebSocket server (serves both static files and WebSocket)
        logger.info("Starting WebSocket server...")
        self._websocket_server = WebSocketServer(
            self.server_config.host,
            self.server_config.port,
            self.server_config.cert_file,
            self.server_config.key_file
        )
        self._websocket_server.set_session_handler(
            self._connection_manager.handle_new_session
        )
        await self._websocket_server.start()

        logger.info(f"Open https://localhost:{self.server_config.port} in Chrome/Edge")
        logger.info("Click through the certificate warning, then click Connect")
        logger.info("Press Ctrl+C to stop")

    async def stop(self):
        """Stop all server components gracefully."""
        logger.info("Shutting down Nimble Server...")

        # Close all WebRTC connections
        if self._connection_manager:
            await self._connection_manager.close_all()

        # Stop WebSocket server
        if self._websocket_server:
            await self._websocket_server.stop()

        # Stop frame generator
        if self._frame_generator:
            self._frame_generator.stop()

        logger.info("Server shutdown complete")

    async def run(self):
        """Run the server until shutdown is requested."""
        await self.start()

        # Wait for shutdown signal
        await self._shutdown_event.wait()

        await self.stop()

    def request_shutdown(self):
        """Request graceful shutdown."""
        self._shutdown_event.set()


def setup_signal_handlers(server: NimbleServer, loop: asyncio.AbstractEventLoop):
    """
    Set up signal handlers for graceful shutdown.

    Args:
        server: The server instance
        loop: The event loop
    """
    def signal_handler():
        logger.info("Received shutdown signal")
        server.request_shutdown()

    # Handle SIGINT (Ctrl+C) and SIGTERM
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, signal_handler)
        except NotImplementedError:
            # Windows doesn't support add_signal_handler
            signal.signal(sig, lambda s, f: signal_handler())


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='Nimble WebRTC/WebTransport Server'
    )
    parser.add_argument(
        '--host',
        default='0.0.0.0',
        help='Host to bind to (default: 0.0.0.0)'
    )
    parser.add_argument(
        '--port',
        type=int,
        default=8443,
        help='Port to bind to (default: 8443)'
    )
    parser.add_argument(
        '--cert',
        default='certs/cert.pem',
        help='Path to TLS certificate (default: certs/cert.pem)'
    )
    parser.add_argument(
        '--key',
        default='certs/key.pem',
        help='Path to TLS private key (default: certs/key.pem)'
    )
    parser.add_argument(
        '--fps',
        type=int,
        default=30,
        help='Frame rate for video (default: 30)'
    )
    parser.add_argument(
        '--width',
        type=int,
        default=640,
        help='Video width (default: 640)'
    )
    parser.add_argument(
        '--height',
        type=int,
        default=480,
        help='Video height (default: 480)'
    )
    parser.add_argument(
        '--ball-radius',
        type=int,
        default=20,
        help='Ball radius in pixels (default: 20)'
    )
    parser.add_argument(
        '--ball-speed-x',
        type=float,
        default=5.0,
        help='Ball horizontal speed (default: 5.0)'
    )
    parser.add_argument(
        '--ball-speed-y',
        type=float,
        default=3.0,
        help='Ball vertical speed (default: 3.0)'
    )
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )

    return parser.parse_args()


def main():
    """Main entry point."""
    args = parse_args()

    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Create configurations from arguments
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

    # Verify certificate files exist
    cert_path = Path(server_config.cert_file)
    key_path = Path(server_config.key_file)

    if not cert_path.exists() or not key_path.exists():
        logger.error(
            f"TLS certificates not found!\n"
            f"Expected:\n"
            f"  - {cert_path.absolute()}\n"
            f"  - {key_path.absolute()}\n\n"
            f"Generate certificates with:\n"
            f"  openssl req -x509 -newkey rsa:4096 -keyout {key_path} "
            f"-out {cert_path} -days 365 -nodes -subj '/CN=localhost'"
        )
        sys.exit(1)

    # Create and run server
    server = NimbleServer(server_config, video_config, ball_config)

    # Get or create event loop
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    # Setup signal handlers
    setup_signal_handlers(server, loop)

    try:
        loop.run_until_complete(server.run())
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    finally:
        loop.close()


if __name__ == '__main__':
    main()
