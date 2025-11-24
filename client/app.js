/**
 * Main Application for Nimble WebRTC Ball Tracker
 *
 * Handles WebSocket connection, WebRTC signaling, and coordinates
 * the ball tracking pipeline.
 *
 * Design Decision: Using WebSocket instead of WebTransport for signaling
 * to bypass QUIC certificate strictness issues with self-signed certs.
 * WebSocket uses regular HTTPS/TLS which Chrome handles more gracefully.
 */

class NimbleClient {
    constructor() {
        // DOM elements
        this.video = document.getElementById('video');
        this.overlay = document.getElementById('overlay');
        this.connectBtn = document.getElementById('connect-btn');
        this.disconnectBtn = document.getElementById('disconnect-btn');
        this.wsStatus = document.getElementById('wt-status');  // Reuse wt-status for WS
        this.rtcStatus = document.getElementById('rtc-status');
        this.consoleOutput = document.getElementById('console');

        // Metric displays
        this.errorXDisplay = document.getElementById('error-x');
        this.errorYDisplay = document.getElementById('error-y');
        this.errorDistDisplay = document.getElementById('error-distance');
        this.detectedPosDisplay = document.getElementById('detected-pos');
        this.actualPosDisplay = document.getElementById('actual-pos');
        this.fpsDisplay = document.getElementById('fps');

        // WebSocket
        this.ws = null;

        // WebRTC
        this.peerConnection = null;

        // Ball tracker
        this.ballTracker = new BallTracker(this.video, this.overlay);

        // Tracking loop
        this.trackingInterval = null;

        // Keepalive
        this.keepAliveInterval = null;

        // Bind event handlers
        this.connectBtn.addEventListener('click', () => this.connect());
        this.disconnectBtn.addEventListener('click', () => this.disconnect());

        this.log('Client initialized', 'info');
    }

    /**
     * Log a message to the console panel.
     */
    log(message, level = 'log') {
        const entry = document.createElement('div');
        entry.className = level;
        const timestamp = new Date().toLocaleTimeString();
        entry.textContent = `[${timestamp}] ${message}`;
        this.consoleOutput.appendChild(entry);
        this.consoleOutput.scrollTop = this.consoleOutput.scrollHeight;
        console[level]?.(message) || console.log(message);
    }

    /**
     * Update connection status displays.
     */
    setStatus(element, status) {
        element.textContent = status.charAt(0).toUpperCase() + status.slice(1);
        element.className = `status-value ${status}`;
    }

    /**
     * Connect to the server via WebSocket.
     */
    async connect() {
        try {
            this.log('Connecting to WebSocket server...', 'info');
            this.setStatus(this.wsStatus, 'connecting');
            this.connectBtn.disabled = true;

            // Get server URL - WebSocket on same port as HTTPS
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            const url = `${protocol}//${window.location.host}/ws`;

            this.ws = new WebSocket(url);

            // Wait for connection
            await new Promise((resolve, reject) => {
                this.ws.onopen = () => {
                    this.log('WebSocket connected', 'info');
                    this.setStatus(this.wsStatus, 'connected');
                    resolve();
                };
                this.ws.onerror = (error) => {
                    reject(new Error('WebSocket connection failed'));
                };
            });

            // Set up message handler
            this.ws.onmessage = (event) => {
                try {
                    const message = JSON.parse(event.data);
                    this.handleMessage(message);
                } catch (error) {
                    this.log(`Message parsing error: ${error.message}`, 'error');
                }
            };

            // Handle close
            this.ws.onclose = (event) => {
                this.log(`WebSocket closed: ${event.reason || 'connection lost'}`, 'warn');
                this.disconnect();
            };

            // Handle errors
            this.ws.onerror = (error) => {
                this.log('WebSocket error', 'error');
            };

            // Start keepalive pings
            this.startKeepAlive();

            // Start WebRTC connection
            await this.startWebRTC();

            this.disconnectBtn.disabled = false;

        } catch (error) {
            this.log(`Connection failed: ${error.message}`, 'error');
            this.setStatus(this.wsStatus, 'disconnected');
            this.connectBtn.disabled = false;
            await this.disconnect();
        }
    }

    /**
     * Send a message to the server via WebSocket.
     */
    sendMessage(message) {
        if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;

        try {
            this.ws.send(JSON.stringify(message));
        } catch (error) {
            this.log(`Send error: ${error.message}`, 'error');
        }
    }

    /**
     * Handle incoming messages from the server.
     */
    handleMessage(message) {
        switch (message.type) {
            case 'sdp_answer':
                this.handleSdpAnswer(message);
                break;

            case 'error_report':
                this.handleErrorReport(message);
                break;

            case 'pong':
                // Keepalive response
                break;

            default:
                this.log(`Unknown message type: ${message.type}`, 'warn');
        }
    }

    /**
     * Start WebRTC connection and send SDP offer.
     */
    async startWebRTC() {
        this.log('Starting WebRTC connection...', 'info');
        this.setStatus(this.rtcStatus, 'connecting');

        // Create peer connection
        this.peerConnection = new RTCPeerConnection({
            iceServers: []  // No STUN/TURN needed for localhost
        });

        // Handle incoming tracks
        this.peerConnection.ontrack = (event) => {
            this.log('Received video track', 'info');
            this.video.srcObject = event.streams[0];

            // Start tracking once video is playing
            this.video.onloadedmetadata = () => {
                this.log('Video metadata loaded', 'info');
                this.startTracking();
            };
        };

        // Handle connection state changes
        this.peerConnection.onconnectionstatechange = () => {
            const state = this.peerConnection.connectionState;
            this.log(`WebRTC state: ${state}`, 'info');

            if (state === 'connected') {
                this.setStatus(this.rtcStatus, 'connected');
            } else if (state === 'failed' || state === 'disconnected') {
                this.setStatus(this.rtcStatus, 'disconnected');
            }
        };

        // Handle ICE connection state
        this.peerConnection.oniceconnectionstatechange = () => {
            this.log(`ICE state: ${this.peerConnection.iceConnectionState}`, 'log');
        };

        // Add transceiver to receive video
        this.peerConnection.addTransceiver('video', { direction: 'recvonly' });

        // Create offer
        const offer = await this.peerConnection.createOffer();
        await this.peerConnection.setLocalDescription(offer);

        this.log('Sending SDP offer', 'info');

        // Send offer to server via WebSocket
        this.sendMessage({
            type: 'sdp_offer',
            sdp: offer.sdp,
            sdp_type: offer.type
        });
    }

    /**
     * Handle SDP answer from server.
     */
    async handleSdpAnswer(message) {
        this.log('Received SDP answer', 'info');

        const answer = new RTCSessionDescription({
            sdp: message.sdp,
            type: message.sdp_type
        });

        await this.peerConnection.setRemoteDescription(answer);
        this.log('Remote description set', 'info');
    }

    /**
     * Handle error report from server.
     */
    handleErrorReport(message) {
        // Update displays
        this.errorXDisplay.textContent = message.error_x?.toFixed(2) || '0.00';
        this.errorYDisplay.textContent = message.error_y?.toFixed(2) || '0.00';
        this.errorDistDisplay.textContent = message.error_distance?.toFixed(2) || '0.00';
        this.actualPosDisplay.textContent = `(${message.actual_x?.toFixed(0) || 0}, ${message.actual_y?.toFixed(0) || 0})`;
    }

    /**
     * Start periodic pings to keep the WebSocket session alive.
     */
    startKeepAlive() {
        this.stopKeepAlive();
        this.keepAliveInterval = setInterval(() => {
            if (this.ws && this.ws.readyState === WebSocket.OPEN) {
                this.sendMessage({ type: 'ping' });
            }
        }, 10000); // every 10s
    }

    /**
     * Stop keepalive pings.
     */
    stopKeepAlive() {
        if (this.keepAliveInterval) {
            clearInterval(this.keepAliveInterval);
            this.keepAliveInterval = null;
        }
    }

    /**
     * Start the ball tracking loop.
     */
    startTracking() {
        this.log('Starting ball tracking', 'info');

        // Track at ~30 FPS
        this.trackingInterval = setInterval(() => {
            // Detect ball position
            const position = this.ballTracker.detectBall();

            if (position) {
                // Draw overlay
                this.ballTracker.drawOverlay(position);

                // Update display
                this.detectedPosDisplay.textContent = `(${Math.round(position.x)}, ${Math.round(position.y)})`;

                // Send to server
                this.sendMessage({
                    type: 'ball_position',
                    x: position.x,
                    y: position.y
                });
            }

            // Update FPS
            this.fpsDisplay.textContent = this.ballTracker.getFps();

        }, 33);  // ~30 FPS
    }

    /**
     * Stop ball tracking.
     */
    stopTracking() {
        if (this.trackingInterval) {
            clearInterval(this.trackingInterval);
            this.trackingInterval = null;
        }
        this.ballTracker.clearOverlay();
    }

    /**
     * Disconnect from server and clean up resources.
     */
    async disconnect() {
        this.log('Disconnecting...', 'info');

        // Stop tracking
        this.stopTracking();
        this.stopKeepAlive();

        // Close WebRTC
        if (this.peerConnection) {
            this.peerConnection.close();
            this.peerConnection = null;
        }
        this.setStatus(this.rtcStatus, 'disconnected');

        // Close WebSocket
        if (this.ws) {
            try {
                this.ws.close();
            } catch (e) {
                // Ignore close errors
            }
            this.ws = null;
        }
        this.setStatus(this.wsStatus, 'disconnected');

        // Clear video
        this.video.srcObject = null;

        // Reset buttons
        this.connectBtn.disabled = false;
        this.disconnectBtn.disabled = true;

        this.log('Disconnected', 'info');
    }
}

// Initialize client when page loads
window.addEventListener('DOMContentLoaded', () => {
    window.client = new NimbleClient();
});
