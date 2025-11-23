# Nimble WebRTC/WebTransport Ball Tracker

A real-time ball tracking application demonstrating WebRTC video streaming with WebTransport signaling.

## Overview

This application creates a bouncing ball animation on the server, streams it to the browser over WebRTC (H.264), and tracks the ball position in real-time. The client detects the ball using color-based tracking and sends coordinates back to the server via WebTransport for error calculation.

## Architecture

```
┌─────────────────┐         WebTransport (QUIC/HTTP3)        ┌─────────────────┐
│                 │ ──────────────────────────────────────── │                 │
│  Python Server  │         SDP Offer/Answer                 │   Web Client    │
│                 │         Ball Position Updates            │                 │
│  - aioquic      │         Error Reports                    │  - WebTransport │
│  - aiortc       │ ──────────────────────────────────────── │  - WebRTC       │
│  - OpenCV       │                                          │  - Canvas       │
│                 │         WebRTC (SRTP)                     │                 │
│  Frame Gen ────┼────────────────────────────────────────── │  Video Display  │
│  (multiproc)   │         H.264 Video Stream                │  Ball Tracking  │
└─────────────────┘                                          └─────────────────┘
```

## Features

- **WebTransport Signaling**: Low-latency bidirectional communication over QUIC
- **WebRTC Video Streaming**: H.264 encoded video at configurable frame rates
- **Real-time Ball Tracking**: Color-based detection using Canvas API
- **Error Calculation**: Server computes tracking error in real-time
- **Multiprocess Frame Generation**: Separate process for CPU-intensive animation
- **Graceful Shutdown**: Proper signal handling for clean termination
- **Kubernetes Ready**: Complete manifests for container orchestration

## Quick Start

### Prerequisites

- Python 3.11+
- OpenSSL (for certificate generation)
- Modern browser with WebTransport support (Chrome 97+, Edge 97+)

### 1. Clone and Setup

```bash
cd nimble-challenge

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or: venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt
```

### 2. Generate TLS Certificates

WebTransport requires HTTPS. Generate self-signed certificates:

```bash
mkdir -p certs
openssl req -x509 -newkey rsa:4096 \
  -keyout certs/key.pem \
  -out certs/cert.pem \
  -days 365 -nodes \
  -subj "/CN=localhost"
```

### 3. Run the Server

```bash
python server/main.py --host 0.0.0.0 --port 4433 --fps 30
```

### 4. Trust the Certificate

Before accessing the app, you need to trust the self-signed certificate:

**Chrome/Edge:**
1. Navigate to `https://localhost:4433`
2. Click "Advanced" → "Proceed to localhost (unsafe)"
3. Alternatively, import `certs/cert.pem` to your system's trusted certificates

### 5. Access the Application

Open `https://localhost:4433` in your browser and click "Connect".

## Configuration

### Command Line Options

```bash
python server/main.py --help

Options:
  --host         Host to bind (default: 0.0.0.0)
  --port         Port to bind (default: 4433)
  --cert         TLS certificate path
  --key          TLS private key path
  --fps          Video frame rate (default: 30)
  --width        Video width (default: 640)
  --height       Video height (default: 480)
  --ball-radius  Ball radius in pixels (default: 20)
  --ball-speed-x Horizontal ball speed (default: 5.0)
  --ball-speed-y Vertical ball speed (default: 3.0)
  -v, --verbose  Enable debug logging
```

### Environment Variables

```bash
export VIDEO_FPS=60
export VIDEO_WIDTH=1280
export VIDEO_HEIGHT=720
export BALL_RADIUS=30
python server/main.py
```

## Project Structure

```
nimble-challenge/
├── server/
│   ├── main.py              # Entry point with signal handling
│   ├── config.py            # Configuration management
│   ├── frame_generator.py   # Multiprocess ball animation
│   ├── video_encoder.py     # H.264 encoding & position tracking
│   ├── webtransport_server.py # WebTransport/HTTP3 server
│   ├── webrtc_handler.py    # WebRTC peer connections
│   └── tests/               # Unit tests
├── client/
│   ├── index.html           # Main page
│   ├── app.js               # WebTransport & WebRTC client
│   ├── ball-tracker.js      # Ball detection algorithm
│   └── styles.css           # UI styles
├── certs/                   # TLS certificates
├── docker/
│   ├── Dockerfile
│   └── docker-compose.yml
├── k8s/                     # Kubernetes manifests
├── requirements.txt
└── README.md
```

## How It Works

### Server-Side

1. **Frame Generation**: A separate process generates frames with a bouncing ball using OpenCV
2. **Video Encoding**: Frames are encoded to H.264 using PyAV (FFmpeg)
3. **WebTransport**: aioquic serves the client and handles signaling
4. **WebRTC**: aiortc manages peer connections and streams video

### Client-Side

1. **WebTransport**: Establishes connection and handles SDP exchange
2. **WebRTC**: Receives video stream and displays in `<video>` element
3. **Ball Tracking**: Captures frames to canvas, detects red ball by color
4. **Error Display**: Shows real-time tracking error from server

### Message Protocol

```javascript
// Client → Server
{ type: 'sdp_offer', sdp: '...', sdp_type: 'offer' }
{ type: 'ball_position', x: 123.4, y: 567.8 }

// Server → Client
{ type: 'sdp_answer', sdp: '...', sdp_type: 'answer' }
{ type: 'error_report', error_x: 1.5, error_y: 2.3, error_distance: 2.8, actual_x: 124.9, actual_y: 570.1 }
```

## Testing

```bash
# Run all tests
pytest server/tests/ -v

# Run with coverage
pytest server/tests/ --cov=server --cov-report=html

# Run specific test file
pytest server/tests/test_frame_generator.py -v
```

## Docker Deployment

```bash
# Build image
docker build -t nimble-challenge -f docker/Dockerfile .

# Run container
docker run -p 4433:4433/tcp -p 4433:4433/udp \
  -v $(pwd)/certs:/app/certs:ro \
  nimble-challenge

# Using docker-compose
docker-compose -f docker/docker-compose.yml up --build
```

## Kubernetes Deployment

See [k8s/README.md](k8s/README.md) for detailed instructions.

Quick start with minikube:

```bash
# Build image in minikube
eval $(minikube docker-env)
docker build -t nimble-challenge:latest -f docker/Dockerfile .

# Create namespace and secret
kubectl create namespace nimble-challenge
kubectl create secret tls nimble-tls \
  --cert=certs/cert.pem --key=certs/key.pem \
  -n nimble-challenge

# Deploy
kubectl apply -f k8s/

# Access
minikube service nimble-server -n nimble-challenge --url
```

## Design Decisions

### Why Python?

- **aiortc**: Most mature WebRTC implementation for Python
- **aioquic**: Excellent QUIC/WebTransport support
- **PyAV**: Direct FFmpeg bindings for efficient H.264 encoding
- **OpenCV**: Fast image processing for frame generation

### Why Multiprocessing for Frame Generation?

Frame generation is CPU-intensive (OpenCV operations). Using a separate process avoids Python's GIL limitations and enables true parallel execution. A queue connects the generator to the main async loop.

### Why Color-Based Ball Detection?

Simple and effective for a solid-colored ball against a white background. More robust approaches (ML-based tracking) would be overkill for this use case and add unnecessary dependencies.

### Why Real-Time Error Calculation?

The requirement specifies computing error against the "actual location in real-time, not against the same frame." This simulates network latency effects - by the time the client detects and sends a position, the ball has moved. This demonstrates the challenge of real-time tracking systems.

## Known Limitations

1. **Browser Support**: WebTransport is only supported in Chromium-based browsers
2. **Self-Signed Certs**: Must manually trust the certificate in the browser
3. **Single Connection**: Currently optimized for one client at a time
4. **No STUN/TURN**: Direct connection only (no NAT traversal)

## Browser Compatibility

| Browser | WebTransport | WebRTC | Status |
|---------|-------------|--------|--------|
| Chrome 97+ | ✅ | ✅ | Full support |
| Edge 97+ | ✅ | ✅ | Full support |
| Firefox | ❌ | ✅ | No WebTransport |
| Safari | ❌ | ✅ | No WebTransport |

## Troubleshooting

### "Connection failed" in browser

1. Ensure the certificate is trusted
2. Check server is running: `netstat -an | grep 4433`
3. Try accessing `https://localhost:4433` directly first

### "No video displayed"

1. Check browser console for errors
2. Verify WebRTC connection state
3. Ensure camera permissions are not blocking

### High CPU usage

- Reduce frame rate: `--fps 15`
- Reduce resolution: `--width 320 --height 240`

### Server won't start

- Check port 4433 is available
- Verify certificate files exist
- Run with `--verbose` for detailed logs

## Performance Tuning

```bash
# Low latency, low resource
python server/main.py --fps 15 --width 320 --height 240

# High quality
python server/main.py --fps 60 --width 1280 --height 720
```

## License

This project was created for the Nimble Programming Challenge 2025.

## Author

Dinesh
