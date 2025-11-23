"""
Nimble WebRTC/WebTransport Server Package.

This package implements a server that:
1. Streams a bouncing ball video over WebRTC (H.264 encoded)
2. Handles signaling over WebTransport
3. Tracks ball position and calculates error against client detection
"""

from .config import ServerConfig, VideoConfig, BallConfig, load_config_from_env
from .frame_generator import FrameGeneratorProcess, FrameData, BallPhysics
from .video_encoder import H264Encoder, BallVideoStreamTrack, PositionTracker
from .webtransport_server import WebTransportServer, WebTransportSession
from .webrtc_handler import WebRTCHandler, ConnectionManager

__all__ = [
    'ServerConfig',
    'VideoConfig',
    'BallConfig',
    'load_config_from_env',
    'FrameGeneratorProcess',
    'FrameData',
    'BallPhysics',
    'H264Encoder',
    'BallVideoStreamTrack',
    'PositionTracker',
    'WebTransportServer',
    'WebTransportSession',
    'WebRTCHandler',
    'ConnectionManager',
]
