# Nimble WebRTC/WebTransport Server Dockerfile
#
# Multi-stage build for optimal image size
# Uses Python 3.11 slim base for compatibility with aioquic and aiortc

# Build stage - install dependencies
FROM python:3.11-slim as builder

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libffi-dev \
    libssl-dev \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install Python dependencies
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Runtime stage
FROM python:3.11-slim

# Install runtime dependencies
# - libgl1: Required by OpenCV
# - libglib2.0-0: Required by OpenCV
# - libsm6, libxext6, libxrender1: X11 libraries for OpenCV
# - ffmpeg: Required for video encoding
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Create non-root user for security
RUN useradd -m -u 1000 appuser

# Set working directory
WORKDIR /app

# Copy application code
COPY server/ /app/server/
COPY client/ /app/client/
COPY certs/ /app/certs/

# Change ownership to non-root user
RUN chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

# Expose WebTransport/HTTPS port
EXPOSE 4433/udp
EXPOSE 4433/tcp

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import socket; s=socket.socket(); s.connect(('localhost', 4433)); s.close()" || exit 1

# Default environment variables
ENV SERVER_HOST=0.0.0.0
ENV SERVER_PORT=4433
ENV VIDEO_FPS=30
ENV VIDEO_WIDTH=640
ENV VIDEO_HEIGHT=480

# Run the server
ENTRYPOINT ["python", "server/main.py"]
CMD ["--host", "0.0.0.0", "--port", "4433"]
