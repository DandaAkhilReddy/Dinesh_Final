"""
WebRTC handler for managing peer connections and video streaming.

Design Decision: Using aiortc for WebRTC because it's the standard Python
WebRTC implementation. It provides full WebRTC functionality including
ICE, DTLS, SRTP, and media handling.
"""

import asyncio
import logging
import re
import os
from typing import Optional, Callable
from aiortc import RTCPeerConnection, RTCSessionDescription, RTCConfiguration, RTCIceServer

from frame_generator import FrameGeneratorProcess
from video_encoder import BallVideoStreamTrack, PositionTracker
from webtransport_server import WebTransportSession
from config import VideoConfig, BallConfig

logger = logging.getLogger(__name__)


class WebRTCHandler:
    """
    Handles WebRTC peer connections for a single client.

    Manages the complete lifecycle of a WebRTC connection including
    SDP exchange, video track setup, and position tracking.
    """

    def __init__(
        self,
        session: WebTransportSession,
        frame_generator: FrameGeneratorProcess,
        video_config: VideoConfig
    ):
        """
        Initialize the WebRTC handler.

        Args:
            session: WebTransport session for signaling
            frame_generator: Frame generator for video content
            video_config: Video configuration
        """
        self.session = session
        self.frame_generator = frame_generator
        self.video_config = video_config

        self._pc: Optional[RTCPeerConnection] = None
        self._video_track: Optional[BallVideoStreamTrack] = None
        self._position_tracker = PositionTracker()
        self._closed = False

    async def handle_offer(self, sdp: str, sdp_type: str) -> dict:
        """
        Handle an SDP offer from the client.

        Creates a peer connection, adds the video track, and generates
        an SDP answer.

        Args:
            sdp: The SDP offer string
            sdp_type: The SDP type (should be 'offer')

        Returns:
            Dictionary with SDP answer
        """
        logger.info("Handling SDP offer")

        # Create peer connection
        # Note: For Docker deployment, ICE may need TURN servers for relay
        # For localhost testing, direct host candidates should work
        self._pc = RTCPeerConnection()

        # Set up event handlers
        @self._pc.on("connectionstatechange")
        async def on_connection_state_change():
            logger.info(f"Connection state: {self._pc.connectionState}")
            if self._pc.connectionState == "failed":
                await self.close()

        @self._pc.on("iceconnectionstatechange")
        async def on_ice_connection_state_change():
            logger.info(f"ICE connection state: {self._pc.iceConnectionState}")

        # Create and add video track
        self._video_track = BallVideoStreamTrack(
            self.frame_generator,
            self.video_config
        )
        self._pc.addTrack(self._video_track)

        # Set remote description (the offer)
        offer = RTCSessionDescription(sdp=sdp, type=sdp_type)
        await self._pc.setRemoteDescription(offer)

        # Create answer
        answer = await self._pc.createAnswer()
        await self._pc.setLocalDescription(answer)

        logger.info("SDP answer created")

        # Get the SDP and fix Docker internal IPs for localhost access
        sdp = self._pc.localDescription.sdp

        # Replace Docker internal IPs (172.x.x.x) with 127.0.0.1
        # This is necessary because Docker Desktop runs in a VM
        sdp = re.sub(
            r'IN IP4 172\.\d+\.\d+\.\d+',
            'IN IP4 127.0.0.1',
            sdp
        )
        # Also fix ICE candidates with Docker IPs
        sdp = re.sub(
            r'(candidate:\S+ \d+ \w+ \d+ )172\.\d+\.\d+\.\d+',
            r'\g<1>127.0.0.1',
            sdp
        )

        return {
            'type': 'sdp_answer',
            'sdp': sdp,
            'sdp_type': self._pc.localDescription.type
        }

    def handle_position_update(self, detected_x: float, detected_y: float) -> dict:
        """
        Handle a ball position update from the client.

        Updates the tracker with current actual position and computes
        the error against the detected position.

        Args:
            detected_x: X coordinate detected by client
            detected_y: Y coordinate detected by client

        Returns:
            Dictionary with error metrics
        """
        # Get current actual position from video track
        if self._video_track:
            actual_pos = self._video_track.get_current_ball_position()
            if actual_pos:
                self._position_tracker.update(
                    actual_pos[0],
                    actual_pos[1],
                    0  # timestamp not critical for error calc
                )

        # Calculate error
        error = self._position_tracker.calculate_error(detected_x, detected_y)

        return {
            'type': 'error_report',
            **error
        }

    async def close(self):
        """Close the WebRTC connection and clean up resources."""
        if self._closed:
            return
        self._closed = True

        if self._pc:
            await self._pc.close()
            self._pc = None

        self._video_track = None
        logger.info("WebRTC connection closed")

    def is_connected(self) -> bool:
        """Check if the peer connection is active."""
        if self._pc is None:
            return False
        return self._pc.connectionState in ["connected", "connecting"]


class ConnectionManager:
    """
    Manages multiple WebRTC connections.

    Provides a central point to create, track, and clean up all
    WebRTC handlers in the application.
    """

    def __init__(self, video_config: VideoConfig, ball_config: BallConfig):
        """
        Initialize the connection manager.

        Args:
            video_config: Video configuration
            ball_config: Ball configuration
        """
        self.video_config = video_config
        self.ball_config = ball_config

        self._handlers: dict[int, WebRTCHandler] = {}  # session_id -> handler
        self._frame_generator: Optional[FrameGeneratorProcess] = None

    def set_frame_generator(self, generator: FrameGeneratorProcess):
        """
        Set the frame generator to use for all connections.

        Args:
            generator: The frame generator process
        """
        self._frame_generator = generator

    async def handle_new_session(self, session: WebSocketSession):
        """
        Handle a new WebTransport session.

        Creates a WebRTC handler and sets up message handling.

        Args:
            session: The new WebTransport session
        """
        if self._frame_generator is None:
            logger.error("Frame generator not set")
            return

        # Create handler for this session
        handler = WebRTCHandler(
            session,
            self._frame_generator,
            self.video_config
        )
        self._handlers[session.session_id] = handler

        # Set up message handling
        async def message_handler(msg_type: str, message: dict):
            await self._handle_message(session.session_id, msg_type, message)

        session.set_message_handler(message_handler)

        logger.info(f"New WebRTC handler created for session {session.session_id}")

    async def _handle_message(self, session_id: int, msg_type: str, message: dict):
        """
        Handle incoming messages from a session.

        Routes messages to the appropriate handler method.

        Args:
            session_id: The session ID
            msg_type: Message type
            message: Full message dictionary
        """
        handler = self._handlers.get(session_id)
        if handler is None:
            logger.warning(f"No handler for session {session_id}")
            return

        if msg_type == 'sdp_offer':
            # Handle SDP offer
            sdp = message.get('sdp', '')
            sdp_type = message.get('sdp_type', 'offer')
            response = await handler.handle_offer(sdp, sdp_type)
            handler.session.send_message(response)

        elif msg_type == 'ball_position':
            # Handle ball position update
            x = message.get('x', 0)
            y = message.get('y', 0)
            response = handler.handle_position_update(x, y)
            handler.session.send_message(response)

        elif msg_type == 'ping':
            # Simple keepalive
            handler.session.send_message({'type': 'pong'})

        else:
            logger.warning(f"Unknown message type: {msg_type}")

    async def close_all(self):
        """Close all WebRTC connections."""
        for handler in self._handlers.values():
            await handler.close()
        self._handlers.clear()
        logger.info("All WebRTC connections closed")

    async def close_session(self, session_id: int):
        """
        Close a specific session.

        Args:
            session_id: The session ID to close
        """
        handler = self._handlers.pop(session_id, None)
        if handler:
            await handler.close()

    def get_connection_count(self) -> int:
        """Get the number of active connections."""
        return len(self._handlers)
