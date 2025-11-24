/**
 * Main Application for Nimble WebRTC Ball Tracker
 *
 * Handles WebTransport connection, WebRTC signaling, and coordinates
 * the ball tracking pipeline.
 *
 * Design Decision: Using WebTransport for signaling provides low-latency
 * bidirectional communication over QUIC. Note: Requires proper certificate
 * handling for self-signed certs (serverCertificateHashes).
 */

class NimbleClient {
    constructor() {
        // DOM elements
        this.video = document.getElementById('video');
        this.overlay = document.getElementById('overlay');
        this.connectBtn = document.getElementById('connect-btn');
        this.disconnectBtn = document.getElementById('disconnect-btn');
        this.wtStatus = document.getElementById('wt-status');
        this.rtcStatus = document.getElementById('rtc-status');

        // Metric displays
        this.errorXDisplay = document.getElementById('error-x');
        this.errorYDisplay = document.getElementById('error-y');
        this.errorDistDisplay = document.getElementById('error-distance');
        this.detectedPosDisplay = document.getElementById('detected-pos');
        this.actualPosDisplay = document.getElementById('actual-pos');
        this.fpsDisplay = document.getElementById('fps');

        // WebTransport
        this.transport = null;
        this.writer = null;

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
     * Log a message to browser console.
     */
    log(message, level = 'log') {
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
     * Get certificate hash from meta tag for WebTransport.
     */
    getCertHash() {
        const meta = document.querySelector('meta[name="wt-cert-hash"]');
        if (meta) {
            const base64 = meta.content;
            const binary = atob(base64);
            const bytes = new Uint8Array(binary.length);
            for (let i = 0; i < binary.length; i++) {
                bytes[i] = binary.charCodeAt(i);
            }
            return bytes;
        }
        return null;
    }

    /**
     * Connect to the server via WebTransport.
     */
    async connect() {
        try {
            this.log('Connecting to WebTransport server...', 'info');
            this.setStatus(this.wtStatus, 'connecting');
            this.connectBtn.disabled = true;

            // Build WebTransport URL
            const url = `https://${window.location.host}/`;

            // Get certificate hash for self-signed cert
            const certHash = this.getCertHash();
            const options = {};
            if (certHash) {
                options.serverCertificateHashes = [{
                    algorithm: 'sha-256',
                    value: certHash
                }];
            }

            // Create WebTransport connection
            this.transport = new WebTransport(url, options);

            // Wait for connection
            await this.transport.ready;
            this.log('WebTransport connected', 'info');
            this.setStatus(this.wtStatus, 'connected');

            // Start reading incoming streams
            this.readIncomingStreams();

            // Start keepalive pings
            this.startKeepAlive();

            // Start WebRTC connection
            await this.startWebRTC();

            this.disconnectBtn.disabled = false;

            // Handle transport close
            this.transport.closed.then(() => {
                this.log('WebTransport closed', 'warn');
                this.disconnect();
            }).catch((error) => {
                this.log(`WebTransport error: ${error.message}`, 'error');
                this.disconnect();
            });

        } catch (error) {
            this.log(`Connection failed: ${error.message}`, 'error');
            this.setStatus(this.wtStatus, 'disconnected');
            this.connectBtn.disabled = false;
            await this.disconnect();
        }
    }

    /**
     * Read incoming unidirectional streams from server.
     */
    async readIncomingStreams() {
        const reader = this.transport.incomingUnidirectionalStreams.getReader();

        try {
            while (true) {
                const { value: stream, done } = await reader.read();
                if (done) break;

                // Read the stream
                this.readStream(stream);
            }
        } catch (error) {
            this.log(`Stream reader error: ${error.message}`, 'error');
        }
    }

    /**
     * Read data from a single stream.
     */
    async readStream(stream) {
        const reader = stream.getReader();
        let data = new Uint8Array();

        try {
            while (true) {
                const { value, done } = await reader.read();
                if (done) break;

                // Concatenate chunks
                const newData = new Uint8Array(data.length + value.length);
                newData.set(data);
                newData.set(value, data.length);
                data = newData;
            }

            // Parse complete message
            const text = new TextDecoder().decode(data);
            const message = JSON.parse(text);
            this.handleMessage(message);

        } catch (error) {
            this.log(`Stream read error: ${error.message}`, 'error');
        }
    }

    /**
     * Send a message to the server via WebTransport bidirectional stream.
     */
    async sendMessage(message) {
        if (!this.transport) return;

        try {
            // Create a new bidirectional stream for each message
            const stream = await this.transport.createBidirectionalStream();
            const writer = stream.writable.getWriter();

            const data = new TextEncoder().encode(JSON.stringify(message));
            await writer.write(data);
            await writer.close();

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

        // Send offer to server via WebTransport
        await this.sendMessage({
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
     * Start periodic pings to keep the WebTransport session alive.
     */
    startKeepAlive() {
        this.stopKeepAlive();
        this.keepAliveInterval = setInterval(() => {
            if (this.transport) {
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

        // Close WebTransport
        if (this.transport) {
            try {
                this.transport.close();
            } catch (e) {
                // Ignore close errors
            }
            this.transport = null;
        }
        this.setStatus(this.wtStatus, 'disconnected');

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
