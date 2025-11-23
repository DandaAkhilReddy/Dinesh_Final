"""
Unit tests for the frame generator module.

Tests cover:
- Ball physics calculations
- Frame generation
- Worker process lifecycle
"""

import pytest
import numpy as np
import sys
from pathlib import Path

# Add server directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from frame_generator import (
    BallPhysics,
    generate_frame,
    FrameGeneratorProcess,
    FrameData
)
from config import VideoConfig, BallConfig


class TestBallPhysics:
    """Tests for BallPhysics class."""

    def test_initial_position(self):
        """Ball should start at configured position."""
        ball_config = BallConfig(initial_x=100, initial_y=200)
        video_config = VideoConfig()
        physics = BallPhysics(ball_config, video_config)

        x, y = physics.get_position()
        assert x == 100
        assert y == 200

    def test_update_moves_ball(self):
        """Ball should move according to velocity after update."""
        ball_config = BallConfig(
            initial_x=100,
            initial_y=100,
            velocity_x=5.0,
            velocity_y=3.0
        )
        video_config = VideoConfig()
        physics = BallPhysics(ball_config, video_config)

        x, y = physics.update()
        assert x == 105  # 100 + 5
        assert y == 103  # 100 + 3

    def test_bounce_off_right_wall(self):
        """Ball should bounce off right wall."""
        ball_config = BallConfig(
            initial_x=615,  # Near right edge (640 - 20 - 5)
            initial_y=100,
            velocity_x=10.0,
            velocity_y=0.0,
            radius=20
        )
        video_config = VideoConfig(width=640, height=480)
        physics = BallPhysics(ball_config, video_config)

        # First update should trigger bounce
        physics.update()

        # Velocity should be reversed
        assert physics.vx < 0

    def test_bounce_off_left_wall(self):
        """Ball should bounce off left wall."""
        ball_config = BallConfig(
            initial_x=25,  # Near left edge
            initial_y=100,
            velocity_x=-10.0,
            velocity_y=0.0,
            radius=20
        )
        video_config = VideoConfig(width=640, height=480)
        physics = BallPhysics(ball_config, video_config)

        physics.update()
        assert physics.vx > 0

    def test_bounce_off_bottom_wall(self):
        """Ball should bounce off bottom wall."""
        ball_config = BallConfig(
            initial_x=100,
            initial_y=455,  # Near bottom (480 - 20 - 5)
            velocity_x=0.0,
            velocity_y=10.0,
            radius=20
        )
        video_config = VideoConfig(width=640, height=480)
        physics = BallPhysics(ball_config, video_config)

        physics.update()
        assert physics.vy < 0

    def test_bounce_off_top_wall(self):
        """Ball should bounce off top wall."""
        ball_config = BallConfig(
            initial_x=100,
            initial_y=25,  # Near top
            velocity_x=0.0,
            velocity_y=-10.0,
            radius=20
        )
        video_config = VideoConfig(width=640, height=480)
        physics = BallPhysics(ball_config, video_config)

        physics.update()
        assert physics.vy > 0


class TestGenerateFrame:
    """Tests for generate_frame function."""

    def test_frame_dimensions(self):
        """Generated frame should have correct dimensions."""
        video_config = VideoConfig(width=640, height=480)
        ball_config = BallConfig()

        frame = generate_frame(100, 100, video_config, ball_config)

        assert frame.shape == (480, 640, 3)
        assert frame.dtype == np.uint8

    def test_frame_contains_ball(self):
        """Generated frame should contain ball pixels at the ball position."""
        video_config = VideoConfig(width=640, height=480)
        ball_config = BallConfig(
            color=(0, 0, 255),  # Red in BGR
            bg_color=(255, 255, 255)  # White
        )

        frame = generate_frame(100, 100, video_config, ball_config)

        # Check center pixel is ball color (BGR: 0, 0, 255)
        center_pixel = frame[100, 100]
        assert center_pixel[0] == 0  # B
        assert center_pixel[1] == 0  # G
        assert center_pixel[2] == 255  # R

    def test_frame_background_color(self):
        """Pixels away from ball should be background color."""
        video_config = VideoConfig(width=640, height=480)
        ball_config = BallConfig(
            color=(0, 0, 255),
            bg_color=(255, 255, 255),
            radius=20
        )

        frame = generate_frame(100, 100, video_config, ball_config)

        # Check corner pixel (far from ball at 100, 100)
        corner_pixel = frame[0, 0]
        assert corner_pixel[0] == 255  # B
        assert corner_pixel[1] == 255  # G
        assert corner_pixel[2] == 255  # R


class TestFrameGeneratorProcess:
    """Tests for FrameGeneratorProcess class."""

    def test_start_and_stop(self):
        """Process should start and stop cleanly."""
        video_config = VideoConfig(fps=30)
        ball_config = BallConfig()

        generator = FrameGeneratorProcess(video_config, ball_config)
        generator.start()

        assert generator.is_running()

        generator.stop()
        assert not generator.is_running()

    def test_get_frame(self):
        """Should be able to get frames from running generator."""
        video_config = VideoConfig(fps=60)  # High FPS for faster test
        ball_config = BallConfig()

        with FrameGeneratorProcess(video_config, ball_config) as generator:
            frame_data = generator.get_frame(timeout=2.0)

            assert frame_data is not None
            assert isinstance(frame_data, FrameData)
            assert frame_data.frame.shape == (480, 640, 3)
            assert frame_data.frame_number >= 0

    def test_frame_data_contains_position(self):
        """FrameData should contain ball position."""
        video_config = VideoConfig(fps=60)
        ball_config = BallConfig(initial_x=100, initial_y=200)

        with FrameGeneratorProcess(video_config, ball_config) as generator:
            frame_data = generator.get_frame(timeout=2.0)

            assert frame_data is not None
            # Position should be near initial (first frame)
            assert 90 <= frame_data.ball_x <= 110
            assert 190 <= frame_data.ball_y <= 210

    def test_double_start_raises_error(self):
        """Starting an already running generator should raise error."""
        video_config = VideoConfig(fps=30)
        ball_config = BallConfig()

        generator = FrameGeneratorProcess(video_config, ball_config)
        generator.start()

        try:
            with pytest.raises(RuntimeError):
                generator.start()
        finally:
            generator.stop()

    def test_context_manager(self):
        """Context manager should properly start and stop process."""
        video_config = VideoConfig(fps=30)
        ball_config = BallConfig()

        with FrameGeneratorProcess(video_config, ball_config) as generator:
            assert generator.is_running()

        assert not generator.is_running()


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
