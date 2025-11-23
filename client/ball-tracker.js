/**
 * Ball Tracker Module
 *
 * Detects the position of a colored ball in video frames using color-based
 * image segmentation. Uses the Canvas API for pixel manipulation.
 *
 * Design Decision: Using simple color detection rather than ML-based tracking
 * because the ball is a known, solid color against a white background. This
 * approach is fast, reliable, and has no external dependencies.
 */

class BallTracker {
    /**
     * Initialize the ball tracker.
     *
     * @param {HTMLVideoElement} videoElement - The video element to track
     * @param {HTMLCanvasElement} overlayCanvas - Canvas for visualization overlay
     */
    constructor(videoElement, overlayCanvas) {
        this.video = videoElement;
        this.overlay = overlayCanvas;
        this.overlayCtx = overlayCanvas.getContext('2d');

        // Create internal canvas for frame analysis
        this.analysisCanvas = document.createElement('canvas');
        this.analysisCtx = this.analysisCanvas.getContext('2d', {
            willReadFrequently: true  // Optimize for frequent getImageData calls
        });

        // Target ball color (red in RGB)
        // Matches server's BGR (0, 0, 255) which is RGB (255, 0, 0)
        this.targetColor = { r: 255, g: 0, b: 0 };

        // Color detection threshold (how close to target color)
        this.colorThreshold = 100;

        // Tracking state
        this.lastPosition = null;
        this.frameCount = 0;
        this.fpsStartTime = performance.now();
        this.currentFps = 0;
    }

    /**
     * Set the target ball color for detection.
     *
     * @param {number} r - Red component (0-255)
     * @param {number} g - Green component (0-255)
     * @param {number} b - Blue component (0-255)
     */
    setTargetColor(r, g, b) {
        this.targetColor = { r, g, b };
    }

    /**
     * Set the color detection threshold.
     *
     * @param {number} threshold - Maximum color distance (Euclidean)
     */
    setThreshold(threshold) {
        this.colorThreshold = threshold;
    }

    /**
     * Detect the ball position in the current video frame.
     *
     * Uses a simple centroid calculation of all pixels matching the target color.
     * This is efficient and works well for a single solid-colored ball.
     *
     * @returns {Object|null} Position object {x, y} or null if not detected
     */
    detectBall() {
        if (!this.video.videoWidth || !this.video.videoHeight) {
            return null;
        }

        const width = this.video.videoWidth;
        const height = this.video.videoHeight;

        // Resize canvases to match video
        if (this.analysisCanvas.width !== width || this.analysisCanvas.height !== height) {
            this.analysisCanvas.width = width;
            this.analysisCanvas.height = height;
            this.overlay.width = width;
            this.overlay.height = height;
        }

        // Draw current frame to analysis canvas
        this.analysisCtx.drawImage(this.video, 0, 0);

        // Get pixel data
        const imageData = this.analysisCtx.getImageData(0, 0, width, height);
        const pixels = imageData.data;

        // Find ball position using centroid calculation
        let sumX = 0;
        let sumY = 0;
        let count = 0;

        const { r: targetR, g: targetG, b: targetB } = this.targetColor;
        const threshold = this.colorThreshold;

        // Iterate through all pixels
        for (let y = 0; y < height; y++) {
            for (let x = 0; x < width; x++) {
                const idx = (y * width + x) * 4;
                const r = pixels[idx];
                const g = pixels[idx + 1];
                const b = pixels[idx + 2];

                // Calculate color distance (Euclidean)
                const distance = Math.sqrt(
                    Math.pow(r - targetR, 2) +
                    Math.pow(g - targetG, 2) +
                    Math.pow(b - targetB, 2)
                );

                // If pixel matches target color
                if (distance < threshold) {
                    sumX += x;
                    sumY += y;
                    count++;
                }
            }
        }

        // Calculate FPS
        this.frameCount++;
        const now = performance.now();
        const elapsed = now - this.fpsStartTime;
        if (elapsed >= 1000) {
            this.currentFps = Math.round(this.frameCount * 1000 / elapsed);
            this.frameCount = 0;
            this.fpsStartTime = now;
        }

        // Calculate centroid
        if (count > 0) {
            const x = sumX / count;
            const y = sumY / count;
            this.lastPosition = { x, y };
            return { x, y };
        }

        return this.lastPosition;  // Return last known position
    }

    /**
     * Draw tracking visualization on the overlay canvas.
     *
     * Shows a crosshair at the detected position and a circle around the ball.
     *
     * @param {Object} position - Position object {x, y}
     */
    drawOverlay(position) {
        if (!position) return;

        const ctx = this.overlayCtx;
        const width = this.overlay.width;
        const height = this.overlay.height;

        // Clear previous overlay
        ctx.clearRect(0, 0, width, height);

        const { x, y } = position;

        // Draw crosshair
        ctx.strokeStyle = '#00ff00';
        ctx.lineWidth = 2;

        // Horizontal line
        ctx.beginPath();
        ctx.moveTo(x - 15, y);
        ctx.lineTo(x + 15, y);
        ctx.stroke();

        // Vertical line
        ctx.beginPath();
        ctx.moveTo(x, y - 15);
        ctx.lineTo(x, y + 15);
        ctx.stroke();

        // Draw circle around detected area
        ctx.strokeStyle = '#00ff00';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.arc(x, y, 25, 0, Math.PI * 2);
        ctx.stroke();

        // Draw coordinates
        ctx.fillStyle = '#00ff00';
        ctx.font = '12px monospace';
        ctx.fillText(`(${Math.round(x)}, ${Math.round(y)})`, x + 20, y - 10);
    }

    /**
     * Get the current FPS of tracking.
     *
     * @returns {number} Current frames per second
     */
    getFps() {
        return this.currentFps;
    }

    /**
     * Clear the overlay canvas.
     */
    clearOverlay() {
        if (this.overlay.width && this.overlay.height) {
            this.overlayCtx.clearRect(0, 0, this.overlay.width, this.overlay.height);
        }
    }
}

// Export for use in app.js
window.BallTracker = BallTracker;
