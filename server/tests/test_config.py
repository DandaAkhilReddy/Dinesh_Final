"""
Unit tests for configuration module.

Tests cover:
- Default configuration values
- Environment variable loading
"""

import pytest
import os
import sys
from pathlib import Path

# Add server directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import (
    ServerConfig,
    VideoConfig,
    BallConfig,
    load_config_from_env,
    DEFAULT_SERVER_CONFIG,
    DEFAULT_VIDEO_CONFIG,
    DEFAULT_BALL_CONFIG
)


class TestServerConfig:
    """Tests for ServerConfig."""

    def test_default_values(self):
        """ServerConfig should have correct defaults."""
        config = ServerConfig()

        assert config.host == "0.0.0.0"
        assert config.port == 4433
        assert config.cert_file == "certs/cert.pem"
        assert config.key_file == "certs/key.pem"

    def test_custom_values(self):
        """ServerConfig should accept custom values."""
        config = ServerConfig(
            host="127.0.0.1",
            port=8443,
            cert_file="/path/to/cert.pem",
            key_file="/path/to/key.pem"
        )

        assert config.host == "127.0.0.1"
        assert config.port == 8443
        assert config.cert_file == "/path/to/cert.pem"
        assert config.key_file == "/path/to/key.pem"


class TestVideoConfig:
    """Tests for VideoConfig."""

    def test_default_values(self):
        """VideoConfig should have correct defaults."""
        config = VideoConfig()

        assert config.width == 640
        assert config.height == 480
        assert config.fps == 30
        assert config.bitrate == 1_000_000
        assert config.codec == "h264"

    def test_custom_values(self):
        """VideoConfig should accept custom values."""
        config = VideoConfig(
            width=1280,
            height=720,
            fps=60,
            bitrate=2_000_000
        )

        assert config.width == 1280
        assert config.height == 720
        assert config.fps == 60
        assert config.bitrate == 2_000_000


class TestBallConfig:
    """Tests for BallConfig."""

    def test_default_values(self):
        """BallConfig should have correct defaults."""
        config = BallConfig()

        assert config.radius == 20
        assert config.color == (0, 0, 255)  # Red in BGR
        assert config.initial_x == 100
        assert config.initial_y == 100
        assert config.velocity_x == 5.0
        assert config.velocity_y == 3.0
        assert config.bg_color == (255, 255, 255)  # White

    def test_custom_values(self):
        """BallConfig should accept custom values."""
        config = BallConfig(
            radius=30,
            color=(255, 0, 0),  # Blue
            initial_x=200,
            initial_y=300,
            velocity_x=10.0,
            velocity_y=8.0
        )

        assert config.radius == 30
        assert config.color == (255, 0, 0)
        assert config.initial_x == 200
        assert config.initial_y == 300
        assert config.velocity_x == 10.0
        assert config.velocity_y == 8.0


class TestLoadConfigFromEnv:
    """Tests for load_config_from_env function."""

    def test_default_without_env_vars(self):
        """Should return defaults when no env vars set."""
        # Clear relevant env vars
        env_vars = [
            'SERVER_HOST', 'SERVER_PORT', 'CERT_FILE', 'KEY_FILE',
            'VIDEO_WIDTH', 'VIDEO_HEIGHT', 'VIDEO_FPS', 'VIDEO_BITRATE',
            'BALL_RADIUS', 'BALL_VELOCITY_X', 'BALL_VELOCITY_Y'
        ]
        original_values = {}
        for var in env_vars:
            original_values[var] = os.environ.pop(var, None)

        try:
            server, video, ball = load_config_from_env()

            assert server.host == "0.0.0.0"
            assert server.port == 4433
            assert video.fps == 30
            assert ball.radius == 20

        finally:
            # Restore original values
            for var, value in original_values.items():
                if value is not None:
                    os.environ[var] = value

    def test_load_from_env_vars(self):
        """Should load values from environment variables."""
        # Set test env vars
        os.environ['SERVER_HOST'] = '127.0.0.1'
        os.environ['SERVER_PORT'] = '8080'
        os.environ['VIDEO_FPS'] = '60'
        os.environ['BALL_RADIUS'] = '25'

        try:
            server, video, ball = load_config_from_env()

            assert server.host == '127.0.0.1'
            assert server.port == 8080
            assert video.fps == 60
            assert ball.radius == 25

        finally:
            # Clean up
            del os.environ['SERVER_HOST']
            del os.environ['SERVER_PORT']
            del os.environ['VIDEO_FPS']
            del os.environ['BALL_RADIUS']


class TestDefaultConfigs:
    """Tests for default configuration instances."""

    def test_default_server_config(self):
        """DEFAULT_SERVER_CONFIG should be a ServerConfig instance."""
        assert isinstance(DEFAULT_SERVER_CONFIG, ServerConfig)
        assert DEFAULT_SERVER_CONFIG.port == 4433

    def test_default_video_config(self):
        """DEFAULT_VIDEO_CONFIG should be a VideoConfig instance."""
        assert isinstance(DEFAULT_VIDEO_CONFIG, VideoConfig)
        assert DEFAULT_VIDEO_CONFIG.fps == 30

    def test_default_ball_config(self):
        """DEFAULT_BALL_CONFIG should be a BallConfig instance."""
        assert isinstance(DEFAULT_BALL_CONFIG, BallConfig)
        assert DEFAULT_BALL_CONFIG.radius == 20


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
