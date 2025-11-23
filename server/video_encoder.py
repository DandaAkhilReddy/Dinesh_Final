"""
H.264 video encoder module for WebRTC streaming.

Design Decision: Using PyAV (FFmpeg bindings) for H.264 encoding because it provides
efficient native encoding and integrates well with aiortc's VideoStreamTrack.
The encoder converts raw BGR frames from OpenCV to H.264 encoded packets.
"""

import asyncio
import fractions
import time
from typing import Optional
import av
import numpy as np
from av import VideoFrame
from av.video.frame import VideoFrame as AVVideoFrame
from aiortc import VideoStreamTrack
from aiortc.mediastreams import MediaStreamError

from frame_generator import FrameGeneratorProcess, FrameData
from config import VideoConfig, DEFAULT_VIDEO_CONFIG


class H264Encoder:
    """
    Encodes raw BGR frames to H.264 format.

    This encoder uses a software x264 encoder for compatibility across
    different platforms and containers.
    """

    def __init__(self, config: VideoConfig):
        """
        Initialize the H.264 encoder.

        Args:
            config: Video configuration with dimensions, fps, and bitrate
        """
        self.config = config
        self._encoder: Optional[av.CodecContext] = None
        self._pts = 0

    def _init_encoder(self):
        """Initialize the codec context for encoding."""
        codec = av.Codec('libx264', 'w')
        self._encoder = codec.create()
        self._encoder.width = self.config.width
        self._encoder.height = self.config.height
        self._encoder.pix_fmt = 'yuv420p'
        self._encoder.time_base = fractions.Fraction(1, self.config.fps)
        self._encoder.bit_rate = self.config.bitrate
        self._encoder.options = {
            'preset': 'ultrafast',
            'tune': 'zerolatency',
            'profile': 'baseline',
        }
        self._encoder.open()

    def encode(self, frame: np.ndarray) -> list:
        """
        Encode a single BGR frame to H.264 packets.

        Args:
            frame: BGR frame as numpy array (height, width, 3)

        Returns:
            List of encoded packets
        """
        if self._encoder is None:
            self._init_encoder()

        # Convert BGR to RGB
        rgb_frame = frame[:, :, ::-1].copy()

        # Create VideoFrame
        video_frame = VideoFrame.from_ndarray(rgb_frame, format='rgb24')

        # Convert to YUV420P for H.264
        video_frame = video_frame.reformat(format='yuv420p')

        # Set presentation timestamp
        video_frame.pts = self._pts
        video_frame.time_base = self._encoder.time_base
        self._pts += 1

        # Encode
        packets = self._encoder.encode(video_frame)
        return packets

    def flush(self) -> list:
        """Flush remaining packets from encoder."""
        if self._encoder:
            return self._encoder.encode(None)
        return []

    def close(self):
        """Close the encoder and release resources."""
        # PyAV CodecContext doesn't have a close() method
        # Just set to None to release the reference
        self._encoder = None


class BallVideoStreamTrack(VideoStreamTrack):
    """
    Custom VideoStreamTrack that streams bouncing ball frames over WebRTC.

    This track consumes frames from the FrameGeneratorProcess and provides
    them as aiortc VideoFrames for WebRTC transmission.
    """

    kind = "video"

    def __init__(
        self,
        frame_generator: FrameGeneratorProcess,
        config: Optional[VideoConfig] = None
    ):
        """
        Initialize the video stream track.

        Args:
            frame_generator: The frame generator process to get frames from
            config: Video configuration (uses default if None)
        """
        super().__init__()
        self.frame_generator = frame_generator
        self.config = config or DEFAULT_VIDEO_CONFIG
        self._start_time: Optional[float] = None
        self._frame_count = 0
        self._current_frame_data: Optional[FrameData] = None

    async def recv(self) -> AVVideoFrame:
        """
        Receive the next video frame.

        This method is called by aiortc to get frames for WebRTC transmission.

        Returns:
            The next VideoFrame

        Raises:
            MediaStreamError: If the stream has ended
        """
        if self._start_time is None:
            self._start_time = time.time()

        # Calculate expected timestamp
        pts = self._frame_count
        time_base = fractions.Fraction(1, self.config.fps)

        # Wait for the appropriate time to deliver this frame
        target_time = self._start_time + (self._frame_count / self.config.fps)
        current_time = time.time()
        wait_time = target_time - current_time

        if wait_time > 0:
            await asyncio.sleep(wait_time)

        # Get frame from generator
        frame_data = self.frame_generator.get_frame(timeout=1.0)

        if frame_data is None:
            # No frame available, generator might have stopped
            if not self.frame_generator.is_running():
                raise MediaStreamError("Frame generator stopped")
            # Return a blank frame if no data available
            blank = np.zeros(
                (self.config.height, self.config.width, 3),
                dtype=np.uint8
            )
            frame_data = FrameData(
                frame=blank,
                ball_x=0,
                ball_y=0,
                timestamp=0,
                frame_number=self._frame_count
            )

        # Store current frame data for position tracking
        self._current_frame_data = frame_data

        # Convert BGR to RGB
        rgb_frame = frame_data.frame[:, :, ::-1].copy()

        # Create VideoFrame
        video_frame = VideoFrame.from_ndarray(rgb_frame, format='rgb24')
        video_frame.pts = pts
        video_frame.time_base = time_base

        self._frame_count += 1

        return video_frame

    def get_current_ball_position(self) -> Optional[tuple]:
        """
        Get the ball position from the most recently sent frame.

        Returns:
            Tuple of (x, y) coordinates or None if no frame sent yet
        """
        if self._current_frame_data:
            return (
                self._current_frame_data.ball_x,
                self._current_frame_data.ball_y
            )
        return None


class PositionTracker:
    """
    Tracks actual ball positions for error calculation.

    This class maintains a buffer of recent actual ball positions so we can
    compute the error between client-detected positions and actual positions
    in real-time (against current position, not same-frame position).
    """

    def __init__(self, buffer_size: int = 30):
        """
        Initialize the position tracker.

        Args:
            buffer_size: Number of recent positions to keep
        """
        self._positions: list = []
        self._buffer_size = buffer_size
        self._latest_position: Optional[tuple] = None

    def update(self, x: float, y: float, timestamp: float):
        """
        Update with a new actual ball position.

        Args:
            x: X coordinate of ball center
            y: Y coordinate of ball center
            timestamp: Frame timestamp
        """
        self._latest_position = (x, y, timestamp)
        self._positions.append(self._latest_position)

        # Keep buffer size limited
        if len(self._positions) > self._buffer_size:
            self._positions.pop(0)

    def get_latest_position(self) -> Optional[tuple]:
        """
        Get the most recent actual ball position.

        Returns:
            Tuple of (x, y, timestamp) or None if no positions tracked
        """
        return self._latest_position

    def calculate_error(self, detected_x: float, detected_y: float) -> dict:
        """
        Calculate error between detected position and current actual position.

        As per requirements, this computes error against real-time position,
        not against the same frame that was analyzed.

        Args:
            detected_x: Detected X coordinate from client
            detected_y: Detected Y coordinate from client

        Returns:
            Dictionary with error metrics
        """
        if self._latest_position is None:
            return {
                'error_x': 0,
                'error_y': 0,
                'error_distance': 0,
                'actual_x': 0,
                'actual_y': 0,
            }

        actual_x, actual_y, _ = self._latest_position

        error_x = detected_x - actual_x
        error_y = detected_y - actual_y
        error_distance = (error_x ** 2 + error_y ** 2) ** 0.5

        return {
            'error_x': round(error_x, 2),
            'error_y': round(error_y, 2),
            'error_distance': round(error_distance, 2),
            'actual_x': round(actual_x, 2),
            'actual_y': round(actual_y, 2),
        }


# For testing
if __name__ == "__main__":
    import cv2

    # Test encoder
    config = VideoConfig()
    encoder = H264Encoder(config)

    # Create test frame
    frame = np.zeros((config.height, config.width, 3), dtype=np.uint8)
    cv2.circle(frame, (320, 240), 20, (0, 0, 255), -1)

    # Encode
    packets = encoder.encode(frame)
    print(f"Encoded frame to {len(packets)} packets")

    encoder.close()
    print("Encoder test complete")
