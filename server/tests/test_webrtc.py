"""
Unit tests for WebRTC handler module.

Tests cover:
- WebRTC handler initialization
- Position update handling
- Connection management
"""

import pytest
import asyncio
import sys
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock, patch

# Add server directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from webrtc_handler import WebRTCHandler, ConnectionManager
from frame_generator import FrameGeneratorProcess
from config import VideoConfig, BallConfig


class TestWebRTCHandler:
    """Tests for WebRTCHandler class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.video_config = VideoConfig(fps=30)
        self.ball_config = BallConfig()

        # Create mock session
        self.mock_session = MagicMock()
        self.mock_session.session_id = 1
        self.mock_session.send_message = MagicMock()

        # Create mock frame generator
        self.mock_generator = MagicMock(spec=FrameGeneratorProcess)
        self.mock_generator.is_running.return_value = True

    def test_handler_initialization(self):
        """Handler should initialize with correct components."""
        handler = WebRTCHandler(
            self.mock_session,
            self.mock_generator,
            self.video_config
        )

        assert handler.session == self.mock_session
        assert handler.frame_generator == self.mock_generator
        assert handler.video_config == self.video_config
        assert not handler.is_connected()

    def test_handle_position_update(self):
        """Handler should calculate error for position updates."""
        handler = WebRTCHandler(
            self.mock_session,
            self.mock_generator,
            self.video_config
        )

        # Mock the video track to return a position
        handler._video_track = MagicMock()
        handler._video_track.get_current_ball_position.return_value = (100.0, 200.0)

        response = handler.handle_position_update(105.0, 203.0)

        assert response['type'] == 'error_report'
        assert 'error_x' in response
        assert 'error_y' in response
        assert 'error_distance' in response

    def test_handle_position_update_no_track(self):
        """Handler should handle position update even without video track."""
        handler = WebRTCHandler(
            self.mock_session,
            self.mock_generator,
            self.video_config
        )

        # No video track set
        response = handler.handle_position_update(100.0, 200.0)

        assert response['type'] == 'error_report'
        assert response['error_x'] == 0
        assert response['error_y'] == 0


@pytest.mark.asyncio
class TestWebRTCHandlerAsync:
    """Async tests for WebRTCHandler."""

    async def test_close_handler(self):
        """Handler should close cleanly."""
        mock_session = MagicMock()
        mock_session.session_id = 1
        mock_generator = MagicMock(spec=FrameGeneratorProcess)
        video_config = VideoConfig()

        handler = WebRTCHandler(mock_session, mock_generator, video_config)

        # Close should not raise
        await handler.close()

        # Double close should be safe
        await handler.close()


class TestConnectionManager:
    """Tests for ConnectionManager class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.video_config = VideoConfig(fps=30)
        self.ball_config = BallConfig()

    def test_manager_initialization(self):
        """Manager should initialize correctly."""
        manager = ConnectionManager(self.video_config, self.ball_config)

        assert manager.video_config == self.video_config
        assert manager.ball_config == self.ball_config
        assert manager.get_connection_count() == 0

    def test_set_frame_generator(self):
        """Manager should accept frame generator."""
        manager = ConnectionManager(self.video_config, self.ball_config)
        mock_generator = MagicMock(spec=FrameGeneratorProcess)

        manager.set_frame_generator(mock_generator)

        assert manager._frame_generator == mock_generator


@pytest.mark.asyncio
class TestConnectionManagerAsync:
    """Async tests for ConnectionManager."""

    async def test_handle_new_session(self):
        """Manager should create handler for new session."""
        video_config = VideoConfig()
        ball_config = BallConfig()
        manager = ConnectionManager(video_config, ball_config)

        # Set up frame generator
        mock_generator = MagicMock(spec=FrameGeneratorProcess)
        manager.set_frame_generator(mock_generator)

        # Create mock session
        mock_session = MagicMock()
        mock_session.session_id = 123
        mock_session.set_message_handler = MagicMock()

        await manager.handle_new_session(mock_session)

        # Handler should be created
        assert manager.get_connection_count() == 1
        assert 123 in manager._handlers

        # Session should have message handler set
        mock_session.set_message_handler.assert_called_once()

    async def test_close_all_connections(self):
        """Manager should close all connections."""
        video_config = VideoConfig()
        ball_config = BallConfig()
        manager = ConnectionManager(video_config, ball_config)

        mock_generator = MagicMock(spec=FrameGeneratorProcess)
        manager.set_frame_generator(mock_generator)

        # Add a session
        mock_session = MagicMock()
        mock_session.session_id = 1
        mock_session.set_message_handler = MagicMock()

        await manager.handle_new_session(mock_session)
        assert manager.get_connection_count() == 1

        # Close all
        await manager.close_all()
        assert manager.get_connection_count() == 0

    async def test_close_specific_session(self):
        """Manager should close specific session."""
        video_config = VideoConfig()
        ball_config = BallConfig()
        manager = ConnectionManager(video_config, ball_config)

        mock_generator = MagicMock(spec=FrameGeneratorProcess)
        manager.set_frame_generator(mock_generator)

        # Add multiple sessions
        for i in range(3):
            mock_session = MagicMock()
            mock_session.session_id = i
            mock_session.set_message_handler = MagicMock()
            await manager.handle_new_session(mock_session)

        assert manager.get_connection_count() == 3

        # Close one
        await manager.close_session(1)
        assert manager.get_connection_count() == 2
        assert 1 not in manager._handlers

    async def test_handle_session_without_generator(self):
        """Manager should log error if no generator set."""
        video_config = VideoConfig()
        ball_config = BallConfig()
        manager = ConnectionManager(video_config, ball_config)

        # Don't set frame generator
        mock_session = MagicMock()
        mock_session.session_id = 1

        # Should handle gracefully
        await manager.handle_new_session(mock_session)

        # No handler created
        assert manager.get_connection_count() == 0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
