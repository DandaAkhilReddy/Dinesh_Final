"""
Frame generator module - Spawns a worker process to generate bouncing ball frames.

Design Decision: Using multiprocessing instead of threading because frame generation
is CPU-intensive (OpenCV operations). A separate process avoids Python's GIL limitations
and allows true parallel execution on multi-core systems.
"""

import time
import multiprocessing as mp
from multiprocessing import Process, Queue
from dataclasses import dataclass
from typing import Optional, Tuple
import numpy as np
import cv2

from config import VideoConfig, BallConfig, DEFAULT_VIDEO_CONFIG, DEFAULT_BALL_CONFIG


@dataclass
class FrameData:
    """
    Container for a generated frame and its metadata.

    Attributes:
        frame: The raw BGR frame as numpy array
        ball_x: Actual X coordinate of ball center
        ball_y: Actual Y coordinate of ball center
        timestamp: Frame generation timestamp (seconds)
        frame_number: Sequential frame counter
    """
    frame: np.ndarray
    ball_x: float
    ball_y: float
    timestamp: float
    frame_number: int


class BallPhysics:
    """
    Simulates a bouncing ball with simple physics.

    The ball moves at constant velocity and bounces off screen boundaries.
    This is intentionally simple - no gravity or friction to keep tracking
    predictable for the challenge.
    """

    def __init__(self, config: BallConfig, video_config: VideoConfig):
        """
        Initialize ball physics.

        Args:
            config: Ball configuration (radius, initial position, velocity)
            video_config: Video configuration (frame dimensions)
        """
        self.x = float(config.initial_x)
        self.y = float(config.initial_y)
        self.vx = config.velocity_x
        self.vy = config.velocity_y
        self.radius = config.radius

        # Boundaries (accounting for ball radius)
        self.min_x = self.radius
        self.max_x = video_config.width - self.radius
        self.min_y = self.radius
        self.max_y = video_config.height - self.radius

    def update(self) -> Tuple[float, float]:
        """
        Update ball position for one frame.

        Returns:
            Tuple of (x, y) coordinates of ball center
        """
        # Update position
        self.x += self.vx
        self.y += self.vy

        # Bounce off walls
        if self.x <= self.min_x or self.x >= self.max_x:
            self.vx = -self.vx
            self.x = max(self.min_x, min(self.max_x, self.x))

        if self.y <= self.min_y or self.y >= self.max_y:
            self.vy = -self.vy
            self.y = max(self.min_y, min(self.max_y, self.y))

        return self.x, self.y

    def get_position(self) -> Tuple[float, float]:
        """Get current ball position without updating."""
        return self.x, self.y


def generate_frame(
    ball_x: float,
    ball_y: float,
    video_config: VideoConfig,
    ball_config: BallConfig
) -> np.ndarray:
    """
    Generate a single frame with the ball at the specified position.

    Args:
        ball_x: X coordinate of ball center
        ball_y: Y coordinate of ball center
        video_config: Video configuration
        ball_config: Ball configuration

    Returns:
        BGR frame as numpy array
    """
    # Create blank frame with background color
    frame = np.full(
        (video_config.height, video_config.width, 3),
        ball_config.bg_color,
        dtype=np.uint8
    )

    # Draw the ball
    cv2.circle(
        frame,
        (int(ball_x), int(ball_y)),
        ball_config.radius,
        ball_config.color,
        -1  # Filled circle
    )

    return frame


def frame_generator_worker(
    output_queue: Queue,
    stop_event: mp.Event,
    video_config: VideoConfig,
    ball_config: BallConfig
):
    """
    Worker process function that continuously generates frames.

    This function runs in a separate process and generates frames at the
    configured FPS rate. Frames are placed in a queue for consumption by
    the main process.

    Args:
        output_queue: Queue to place generated FrameData objects
        stop_event: Event to signal shutdown
        video_config: Video configuration
        ball_config: Ball configuration
    """
    physics = BallPhysics(ball_config, video_config)
    frame_interval = 1.0 / video_config.fps
    frame_number = 0
    start_time = time.time()

    while not stop_event.is_set():
        # Calculate target time for this frame
        target_time = start_time + (frame_number * frame_interval)
        current_time = time.time()

        # Wait until it's time to generate the next frame
        if current_time < target_time:
            time.sleep(target_time - current_time)

        # Update ball position
        ball_x, ball_y = physics.update()

        # Generate frame
        frame = generate_frame(ball_x, ball_y, video_config, ball_config)

        # Create frame data
        frame_data = FrameData(
            frame=frame,
            ball_x=ball_x,
            ball_y=ball_y,
            timestamp=time.time() - start_time,
            frame_number=frame_number
        )

        # Put in queue (non-blocking to avoid deadlock on shutdown)
        try:
            # Use a small timeout to allow checking stop_event
            output_queue.put(frame_data, timeout=0.1)
        except:
            # Queue full or other error, skip this frame
            pass

        frame_number += 1


class FrameGeneratorProcess:
    """
    Manager class for the frame generator worker process.

    Provides a clean interface to start, stop, and retrieve frames from
    the worker process.
    """

    def __init__(
        self,
        video_config: Optional[VideoConfig] = None,
        ball_config: Optional[BallConfig] = None,
        queue_size: int = 10
    ):
        """
        Initialize the frame generator.

        Args:
            video_config: Video configuration (uses default if None)
            ball_config: Ball configuration (uses default if None)
            queue_size: Maximum number of frames to buffer
        """
        self.video_config = video_config or DEFAULT_VIDEO_CONFIG
        self.ball_config = ball_config or DEFAULT_BALL_CONFIG
        self.queue_size = queue_size

        self._process: Optional[Process] = None
        self._queue: Optional[Queue] = None
        self._stop_event: Optional[mp.Event] = None

    def start(self):
        """Start the frame generator worker process."""
        if self._process is not None and self._process.is_alive():
            raise RuntimeError("Frame generator is already running")

        self._queue = Queue(maxsize=self.queue_size)
        self._stop_event = mp.Event()

        self._process = Process(
            target=frame_generator_worker,
            args=(
                self._queue,
                self._stop_event,
                self.video_config,
                self.ball_config
            ),
            daemon=True
        )
        self._process.start()

    def stop(self):
        """Stop the frame generator worker process gracefully."""
        if self._stop_event:
            self._stop_event.set()

        if self._process:
            self._process.join(timeout=2.0)
            if self._process.is_alive():
                self._process.terminate()
            self._process = None

        # Clear the queue
        if self._queue:
            while not self._queue.empty():
                try:
                    self._queue.get_nowait()
                except:
                    break
            self._queue = None

        self._stop_event = None

    def get_frame(self, timeout: float = 1.0) -> Optional[FrameData]:
        """
        Get the next frame from the generator.

        Args:
            timeout: Maximum time to wait for a frame (seconds)

        Returns:
            FrameData object or None if timeout
        """
        if self._queue is None:
            return None

        try:
            return self._queue.get(timeout=timeout)
        except:
            return None

    def is_running(self) -> bool:
        """Check if the worker process is running."""
        return self._process is not None and self._process.is_alive()

    def __enter__(self):
        """Context manager entry."""
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop()
        return False


# For testing purposes
if __name__ == "__main__":
    # Quick test of the frame generator
    config_video = VideoConfig(fps=10)
    config_ball = BallConfig()

    with FrameGeneratorProcess(config_video, config_ball) as generator:
        print("Frame generator started")
        for i in range(30):
            frame_data = generator.get_frame()
            if frame_data:
                print(f"Frame {frame_data.frame_number}: "
                      f"Ball at ({frame_data.ball_x:.1f}, {frame_data.ball_y:.1f})")
        print("Test complete")
