"""
Configuration module for the Nimble WebRTC/WebTransport server.

Design Decision: Centralized configuration allows easy modification of server
parameters without code changes. All values can be overridden via environment
variables for container deployment flexibility.
"""

import os
from dataclasses import dataclass
from typing import Tuple


@dataclass
class ServerConfig:
    """Server network configuration."""
    host: str = "0.0.0.0"
    port: int = 8443
    cert_file: str = "certs/cert.pem"
    key_file: str = "certs/key.pem"


@dataclass
class VideoConfig:
    """Video stream configuration."""
    # Frame dimensions
    width: int = 640
    height: int = 480

    # Frame rate (configurable as per requirements)
    fps: int = 30

    # H.264 encoding settings
    bitrate: int = 1_000_000  # 1 Mbps
    codec: str = "h264"


@dataclass
class BallConfig:
    """Bouncing ball animation configuration."""
    # Ball properties
    radius: int = 20
    color: Tuple[int, int, int] = (0, 0, 255)  # BGR format (Red)

    # Physics
    initial_x: int = 100
    initial_y: int = 100
    velocity_x: float = 5.0
    velocity_y: float = 3.0

    # Background color
    bg_color: Tuple[int, int, int] = (255, 255, 255)  # White


def load_config_from_env() -> Tuple[ServerConfig, VideoConfig, BallConfig]:
    """
    Load configuration from environment variables with fallback to defaults.

    Environment variables:
        SERVER_HOST, SERVER_PORT, CERT_FILE, KEY_FILE
        VIDEO_WIDTH, VIDEO_HEIGHT, VIDEO_FPS, VIDEO_BITRATE
        BALL_RADIUS, BALL_VELOCITY_X, BALL_VELOCITY_Y

    Returns:
        Tuple of (ServerConfig, VideoConfig, BallConfig)
    """
    server = ServerConfig(
        host=os.getenv("SERVER_HOST", ServerConfig.host),
        port=int(os.getenv("SERVER_PORT", ServerConfig.port)),
        cert_file=os.getenv("CERT_FILE", ServerConfig.cert_file),
        key_file=os.getenv("KEY_FILE", ServerConfig.key_file),
    )

    video = VideoConfig(
        width=int(os.getenv("VIDEO_WIDTH", VideoConfig.width)),
        height=int(os.getenv("VIDEO_HEIGHT", VideoConfig.height)),
        fps=int(os.getenv("VIDEO_FPS", VideoConfig.fps)),
        bitrate=int(os.getenv("VIDEO_BITRATE", VideoConfig.bitrate)),
    )

    ball = BallConfig(
        radius=int(os.getenv("BALL_RADIUS", BallConfig.radius)),
        velocity_x=float(os.getenv("BALL_VELOCITY_X", BallConfig.velocity_x)),
        velocity_y=float(os.getenv("BALL_VELOCITY_Y", BallConfig.velocity_y)),
    )

    return server, video, ball


# Default configurations
DEFAULT_SERVER_CONFIG = ServerConfig()
DEFAULT_VIDEO_CONFIG = VideoConfig()
DEFAULT_BALL_CONFIG = BallConfig()
