"""
Unit tests for the video encoder module.

Tests cover:
- H.264 encoding
- Position tracking
- Error calculation
"""

import pytest
import numpy as np
import sys
from pathlib import Path

# Add server directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from video_encoder import H264Encoder, PositionTracker
from config import VideoConfig


class TestH264Encoder:
    """Tests for H264Encoder class."""

    def test_encode_frame(self):
        """Should encode a frame without errors."""
        config = VideoConfig(width=640, height=480, fps=30)
        encoder = H264Encoder(config)

        # Create test frame (blank with red circle)
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        frame[200:280, 280:360] = [0, 0, 255]  # Red square

        packets = encoder.encode(frame)

        # First frame might return empty (encoder buffering)
        # but shouldn't raise errors
        assert isinstance(packets, list)

        encoder.close()

    def test_encode_multiple_frames(self):
        """Should encode multiple frames and produce output."""
        config = VideoConfig(width=320, height=240, fps=30)
        encoder = H264Encoder(config)

        total_packets = 0
        for i in range(30):  # Encode 30 frames
            frame = np.zeros((240, 320, 3), dtype=np.uint8)
            frame[100:140, 140:180] = [0, 0, 255]  # Red square

            packets = encoder.encode(frame)
            total_packets += len(packets)

        # Flush remaining packets
        packets = encoder.flush()
        total_packets += len(packets)

        # Should have produced some packets
        assert total_packets > 0

        encoder.close()

    def test_encoder_close(self):
        """Encoder should close cleanly."""
        config = VideoConfig()
        encoder = H264Encoder(config)

        # Encode one frame to initialize
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        encoder.encode(frame)

        # Close should not raise
        encoder.close()

        # Double close should not raise
        encoder.close()


class TestPositionTracker:
    """Tests for PositionTracker class."""

    def test_update_and_get(self):
        """Should track position updates."""
        tracker = PositionTracker()

        tracker.update(100.0, 200.0, 0.0)
        pos = tracker.get_latest_position()

        assert pos is not None
        assert pos[0] == 100.0
        assert pos[1] == 200.0

    def test_calculate_error_exact_match(self):
        """Error should be zero when detected matches actual."""
        tracker = PositionTracker()
        tracker.update(100.0, 200.0, 0.0)

        error = tracker.calculate_error(100.0, 200.0)

        assert error['error_x'] == 0
        assert error['error_y'] == 0
        assert error['error_distance'] == 0

    def test_calculate_error_with_offset(self):
        """Error should reflect offset between detected and actual."""
        tracker = PositionTracker()
        tracker.update(100.0, 200.0, 0.0)

        error = tracker.calculate_error(103.0, 204.0)

        assert error['error_x'] == 3.0
        assert error['error_y'] == 4.0
        assert error['error_distance'] == 5.0  # 3-4-5 triangle

    def test_calculate_error_negative_offset(self):
        """Error should handle negative offsets."""
        tracker = PositionTracker()
        tracker.update(100.0, 200.0, 0.0)

        error = tracker.calculate_error(97.0, 196.0)

        assert error['error_x'] == -3.0
        assert error['error_y'] == -4.0
        assert error['error_distance'] == 5.0

    def test_calculate_error_no_position(self):
        """Error should be zero when no position tracked yet."""
        tracker = PositionTracker()

        error = tracker.calculate_error(100.0, 200.0)

        assert error['error_x'] == 0
        assert error['error_y'] == 0
        assert error['error_distance'] == 0

    def test_buffer_size_limit(self):
        """Buffer should respect size limit."""
        tracker = PositionTracker(buffer_size=5)

        # Add more positions than buffer size
        for i in range(10):
            tracker.update(float(i), float(i * 2), float(i))

        # Buffer should only have last 5
        assert len(tracker._positions) == 5

        # Latest should be the last one added
        pos = tracker.get_latest_position()
        assert pos[0] == 9.0
        assert pos[1] == 18.0

    def test_error_result_contains_actual(self):
        """Error result should include actual position."""
        tracker = PositionTracker()
        tracker.update(150.5, 250.5, 0.0)

        error = tracker.calculate_error(100.0, 200.0)

        assert error['actual_x'] == 150.5
        assert error['actual_y'] == 250.5


class TestPositionTrackerRealTime:
    """Tests for real-time error calculation behavior."""

    def test_error_against_current_not_detected(self):
        """
        Error should be calculated against current position,
        not the position when the detected coordinates were valid.
        This simulates network latency.
        """
        tracker = PositionTracker()

        # Initial position
        tracker.update(100.0, 100.0, 0.0)

        # Simulate ball movement
        tracker.update(110.0, 110.0, 0.1)
        tracker.update(120.0, 120.0, 0.2)

        # Client sends old detected position
        error = tracker.calculate_error(100.0, 100.0)

        # Error should be against current (120, 120), not (100, 100)
        assert error['error_x'] == -20.0
        assert error['error_y'] == -20.0
        assert error['actual_x'] == 120.0
        assert error['actual_y'] == 120.0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
