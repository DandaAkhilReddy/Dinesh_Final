# Nimble WebRTC Ball Tracker

A real-time ball tracking application demonstrating WebRTC video streaming with WebSocket signaling, designed for Docker and Kubernetes deployment.

## Overview

This application creates a bouncing ball animation on the server, streams it to the browser over WebRTC (H.264), and tracks the ball position in real-time. The client detects the ball using color-based tracking and sends coordinates back to the server via WebSocket for error calculation.

## Architecture

```
┌─────────────────┐         WebSocket (wss://)        ┌─────────────────┐
│                 │ ◄────────────────────────────────► │                 │
│  Python Server  │         SDP Offer/Answer          │   Web Client    │
│                 │         Ball Position Updates     │                 │
│  - aiohttp      │         Error Reports             │  - WebSocket    │
│  - aiortc       │ ◄────────────────────────────────► │  - WebRTC       │
│  - OpenCV       │                                   │  - Canvas       │
│                 │         WebRTC (SRTP/UDP)         │                 │
│  Frame Gen ────┼────────────────────────────────────► │  Video Display  │
│  (multiproc)   │         H.264 Video Stream         │  Ball Tracking  │
└─────────────────┘                                   └─────────────────┘
```

## Features

- **WebSocket Signaling**: Reliable bidirectional communication over HTTPS/TLS
- **WebRTC Video Streaming**: H.264 encoded video at configurable frame rates
- **Real-time Ball Tracking**: Color-based detection using Canvas API
- **Error Calculation**: Server computes tracking error in real-time
- **Multiprocess Frame Generation**: Separate process for CPU-intensive animation
- **Docker Ready**: Configured with sysctl port range for WebRTC media
- **Kubernetes Ready**: Complete manifests for container orchestration

## Why WebSocket Instead of WebTransport?

WebTransport over QUIC has strict certificate requirements that Chrome doesn't easily bypass for self-signed certificates. WebSocket over HTTPS allows simple click-through certificate warnings, making development and deployment much easier.

## Browser Compatibility

| Browser | WebTransport | WebRTC | Status |
|---------|-------------|--------|--------|
| Chrome 97+ | ✅ | ✅ | Full support |
| Edge 97+ | ✅ | ✅ | Full support |
| Firefox | ❌ | ✅ | No WebTransport |
| Safari | ❌ | ✅ | No WebTransport |

**Important**: Use Chrome or Edge for this application.

## Prerequisites

- **Python 3.11+** (tested with Python 3.13)
- **OpenSSL** (for certificate generation)
- **Chrome or Edge browser** (WebTransport support required)

### Installing OpenSSL

**Windows:**
```bash
# Using winget
winget install OpenSSL

# Using Chocolatey
choco install openssl

# Or download from: https://slproweb.com/products/Win32OpenSSL.html
# Add to PATH: C:\Program Files\OpenSSL-Win64\bin
```

**Linux:**
```bash
sudo apt install openssl  # Debian/Ubuntu
sudo yum install openssl  # RHEL/CentOS
```

**macOS:**
```bash
brew install openssl
```

## Quick Start

### 1. Clone and Setup

```bash
cd nimble-challenge

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows (Command Prompt):
venv\Scripts\activate.bat

# Windows (PowerShell):
.\venv\Scripts\Activate.ps1

# Linux/macOS:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Generate TLS Certificates

WebTransport requires HTTPS. Use the provided scripts to generate self-signed certificates:

**Windows:**
```bash
scripts\generate_certs.bat
```

**Linux/macOS:**
```bash
chmod +x scripts/generate_certs.sh
./scripts/generate_certs.sh
```

Or manually:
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
python server/main.py --host 0.0.0.0 --port 8443 --fps 30
```

With verbose logging:
```bash
python server/main.py --verbose
```

### 4. Trust the Certificate

Before accessing the app, you must trust the self-signed certificate:

**Chrome/Edge:**
1. Navigate to `https://localhost:8443`
2. Click "Advanced" → "Proceed to localhost (unsafe)"
3. The certificate warning will appear once per browser session

**Alternative: Import to System Store**
- Windows: Double-click `certs/cert.pem` → Install Certificate → Local Machine → Trusted Root Certification Authorities
- macOS: Keychain Access → Import → Trust Always

### 5. Access the Application

Open `https://localhost:8443` in Chrome or Edge and click **Connect**.

## Configuration

### Command Line Arguments

```bash
python server/main.py --help

Options:
  --host HOST           Server bind address (default: 0.0.0.0)
  --port PORT           Server port (default: 8443)
  --cert PATH           TLS certificate path (default: certs/cert.pem)
  --key PATH            TLS private key path (default: certs/key.pem)
  --fps FPS             Video frame rate (default: 30)
  --width WIDTH         Video width in pixels (default: 640)
  --height HEIGHT       Video height in pixels (default: 480)
  --ball-radius RADIUS  Ball radius in pixels (default: 20)
  --ball-speed-x SPEED  Horizontal ball speed (default: 5.0)
  --ball-speed-y SPEED  Vertical ball speed (default: 3.0)
  -v, --verbose         Enable debug logging
```

### Environment Variables

All settings can also be configured via environment variables:

| Variable | CLI Argument | Default | Description |
|----------|-------------|---------|-------------|
| `SERVER_HOST` | `--host` | `0.0.0.0` | Server bind address |
| `SERVER_PORT` | `--port` | `8443` | Server port |
| `CERT_FILE` | `--cert` | `certs/cert.pem` | TLS certificate path |
| `KEY_FILE` | `--key` | `certs/key.pem` | TLS private key path |
| `VIDEO_FPS` | `--fps` | `30` | Frame rate |
| `VIDEO_WIDTH` | `--width` | `640` | Video width |
| `VIDEO_HEIGHT` | `--height` | `480` | Video height |
| `VIDEO_BITRATE` | - | `1000000` | H.264 bitrate (bps) |
| `BALL_RADIUS` | `--ball-radius` | `20` | Ball size in pixels |
| `BALL_VELOCITY_X` | `--ball-speed-x` | `5.0` | Horizontal speed |
| `BALL_VELOCITY_Y` | `--ball-speed-y` | `3.0` | Vertical speed |

**Note**: CLI arguments take precedence over environment variables.

Example using environment variables:
```bash
# Windows
set VIDEO_FPS=60
set VIDEO_WIDTH=1280
python server/main.py

# Linux/macOS
export VIDEO_FPS=60
export VIDEO_WIDTH=1280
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
│   ├── websocket_server.py  # WebSocket/HTTPS server (aiohttp)
│   ├── webrtc_handler.py    # WebRTC peer connections
│   └── tests/               # Unit tests (79 tests)
├── client/
│   ├── index.html           # Main page
│   ├── app.js               # WebSocket & WebRTC client
│   ├── ball-tracker.js      # Ball detection algorithm
│   └── styles.css           # UI styles
├── certs/                   # TLS certificates (generated)
├── docker/
│   ├── Dockerfile
│   └── docker-compose.yml
├── k8s/                     # Kubernetes manifests
├── scripts/
│   ├── generate_certs.sh    # Certificate generation (Linux/macOS)
│   └── generate_certs.bat   # Certificate generation (Windows)
├── requirements.txt
├── conftest.py              # Pytest configuration
└── README.md
```

## Testing

### Run All Tests

```bash
# Activate virtual environment first
# Windows: venv\Scripts\activate.bat
# Linux/macOS: source venv/bin/activate

# Run tests with verbose output
pytest server/tests/ -v

# Run with coverage report
pytest server/tests/ --cov=server --cov-report=html

# Run specific test file
pytest server/tests/test_frame_generator.py -v
```

### Test Coverage

The project includes 79 unit tests covering:
- Configuration management
- Ball physics and frame generation
- H.264 video encoding
- Position tracking and error calculation
- WebRTC connection handling
- WebTransport server and session management
- Main server lifecycle

## Docker Deployment

### Prerequisites
- Docker Desktop installed and running
- Certificates generated in `certs/` directory

### Build and Run

**Important**: WebRTC requires UDP port exposure and sysctl configuration for ICE to work properly.

```bash
# Build image
docker build -t nimble-challenge -f docker/Dockerfile .

# Run container with WebRTC port range
docker run -d \
  -p 8443:8443 \
  -p 40000-40020:40000-40020/udp \
  --sysctl net.ipv4.ip_local_port_range="40000 40020" \
  -v "$(pwd)/certs:/app/certs:ro" \
  --name nimble \
  nimble-challenge
```

**Windows PowerShell:**
```powershell
docker run -d `
  -p 8443:8443 `
  -p 40000-40020:40000-40020/udp `
  --sysctl net.ipv4.ip_local_port_range="40000 40020" `
  -v "${PWD}/certs:/app/certs:ro" `
  --name nimble `
  nimble-challenge
```

**Windows Command Prompt:**
```bash
docker run -d ^
  -p 8443:8443 ^
  -p 40000-40020:40000-40020/udp ^
  --sysctl net.ipv4.ip_local_port_range="40000 40020" ^
  -v "%cd%/certs:/app/certs:ro" ^
  --name nimble ^
  nimble-challenge
```

### Why the sysctl Configuration?

WebRTC uses UDP for media transport. By default, aiortc picks random ephemeral ports which may not be exposed from Docker. The `--sysctl net.ipv4.ip_local_port_range="40000 40020"` restricts the kernel to only use ports 40000-40020, which we explicitly expose with `-p 40000-40020:40000-40020/udp`.

### Using Docker Compose

```bash
cd nimble-challenge
docker-compose -f docker/docker-compose.yml up --build
```

## Kubernetes Deployment

See [k8s/README.md](k8s/README.md) for detailed Kubernetes deployment instructions.

Quick start with minikube:

```bash
# Build image in minikube
eval $(minikube docker-env)
docker build -t nimble-challenge:latest -f docker/Dockerfile .

# Create namespace and TLS secret
kubectl create namespace nimble-challenge
kubectl create secret tls nimble-tls \
  --cert=certs/cert.pem \
  --key=certs/key.pem \
  -n nimble-challenge

# Deploy
kubectl apply -f k8s/

# Get access URL
minikube service nimble-server -n nimble-challenge --url
```

## How It Works

### Server-Side

1. **Frame Generation**: A separate process generates frames with a bouncing ball using OpenCV
2. **Video Encoding**: Frames are encoded to H.264 using PyAV (FFmpeg bindings)
3. **WebSocket/HTTPS**: aiohttp serves the client and handles WebRTC signaling
4. **WebRTC**: aiortc manages peer connections and streams video via UDP

### Client-Side

1. **WebSocket**: Establishes secure connection and handles SDP exchange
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

## Troubleshooting

### "OpenSSL not found" (Windows)

1. Install OpenSSL: `winget install OpenSSL`
2. Add to PATH: `C:\Program Files\OpenSSL-Win64\bin`
3. Restart terminal and verify: `openssl version`

### "Connection failed" in browser

1. **Certificate not trusted**: Navigate to `https://localhost:8443` and accept the certificate warning
2. **Server not running**: Check terminal for errors, verify port 8443 is available
3. **Wrong browser**: Use Chrome 97+ or Edge 97+ (Firefox/Safari don't support WebTransport)

### Port 8443 already in use

```bash
# Windows - find process using port
netstat -ano | findstr :8443
taskkill /PID <PID> /F

# Linux/macOS
lsof -i :8443
kill -9 <PID>

# Or use a different port
python server/main.py --port 8443
```

### No video displayed

1. Check browser console (F12) for WebRTC errors
2. Verify server logs show "WebRTC state: connected"
3. Ensure firewall allows UDP traffic on port 8443

### High CPU usage

Reduce frame rate and resolution:
```bash
python server/main.py --fps 15 --width 320 --height 240
```

### Tests failing

1. Ensure virtual environment is activated
2. Install dependencies: `pip install -r requirements.txt`
3. Run from project root: `pytest server/tests/ -v`

## Performance Tuning

```bash
# Low latency, low resource usage
python server/main.py --fps 15 --width 320 --height 240

# Standard quality
python server/main.py --fps 30 --width 640 --height 480

# High quality
python server/main.py --fps 60 --width 1280 --height 720
```

## Design Decisions

### Why Python?

- **aiortc**: Most mature WebRTC implementation for Python
- **aiohttp**: Robust async HTTP/WebSocket server
- **PyAV**: Direct FFmpeg bindings for efficient H.264 encoding
- **OpenCV**: Fast image processing for frame generation

### Why Multiprocessing for Frame Generation?

Frame generation is CPU-intensive (OpenCV operations). Using a separate process avoids Python's GIL limitations and enables true parallel execution. A queue connects the generator to the main async loop.

### Why Color-Based Ball Detection?

Simple and effective for a solid-colored ball against a white background. More robust approaches (ML-based tracking) would be overkill for this use case and add unnecessary dependencies.

### Why Real-Time Error Calculation?

The requirement specifies computing error against the "actual location in real-time, not against the same frame." This simulates network latency effects - by the time the client detects and sends a position, the ball has moved. This demonstrates the challenge of real-time tracking systems.

## Known Limitations

1. **Self-Signed Certs**: Must manually trust the certificate in the browser
2. **Single Connection**: Currently optimized for one client at a time
3. **No STUN/TURN**: Direct connection only (no NAT traversal)
4. **Docker Port Range**: WebRTC requires UDP port range exposure for ICE

## License

This project was created for the Nimble Programming Challenge 2025.

## Author

Dinesh
