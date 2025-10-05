"""Webcam capture implementation using OpenCV."""

import asyncio
import logging
from typing import Optional
import io

logger = logging.getLogger(__name__)

# Try to import cv2, but make it optional
try:
    import cv2
    import numpy as np
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    logger.warning("OpenCV (cv2) not installed. Webcam functionality will not be available.")
    logger.warning("Install with: pip install opencv-python")


class WebcamCapture:
    """Handles webcam capture using OpenCV."""

    def __init__(self, webcam_index: int = 0):
        self.webcam_index = webcam_index
        self.camera = None
        self.is_initialized = False

    async def initialize(self) -> bool:
        """Initialize the webcam."""
        if not CV2_AVAILABLE:
            logger.error("OpenCV not available. Cannot initialize webcam.")
            return False

        try:
            # Run in executor to avoid blocking
            loop = asyncio.get_event_loop()
            self.camera = await loop.run_in_executor(None, cv2.VideoCapture, self.webcam_index)
            
            if not self.camera or not self.camera.isOpened():
                logger.error(f"Failed to open webcam {self.webcam_index}")
                return False
            
            # Set camera properties for better quality
            self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            self.camera.set(cv2.CAP_PROP_FPS, 30)
            
            self.is_initialized = True
            logger.info(f"Webcam {self.webcam_index} initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error initializing webcam {self.webcam_index}: {e}")
            return False

    async def capture_frame(self) -> Optional[bytes]:
        """Capture a frame from webcam and return JPEG data."""
        if not CV2_AVAILABLE:
            return None
            
        if not self.is_initialized:
            if not await self.initialize():
                return None

        try:
            # Run in executor to avoid blocking
            loop = asyncio.get_event_loop()
            ret, frame = await loop.run_in_executor(None, self.camera.read)
            
            if not ret or frame is None:
                logger.error(f"Failed to capture frame from webcam {self.webcam_index}")
                return None
            
            # Encode frame as JPEG
            encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), 85]
            ret, buffer = await loop.run_in_executor(
                None, 
                cv2.imencode, 
                '.jpg', 
                frame, 
                encode_param
            )
            
            if not ret:
                logger.error("Failed to encode frame as JPEG")
                return None
            
            # Convert to bytes
            image_data = buffer.tobytes()
            logger.debug(f"Captured webcam frame: {len(image_data)} bytes")
            return image_data
            
        except Exception as e:
            logger.error(f"Error capturing webcam frame: {e}")
            return None

    async def test_webcam(self) -> bool:
        """Test if webcam is available and working."""
        if not CV2_AVAILABLE:
            return False
            
        try:
            if not self.is_initialized:
                if not await self.initialize():
                    return False
            
            # Try to capture a test frame
            image_data = await self.capture_frame()
            return image_data is not None
            
        except Exception as e:
            logger.error(f"Error testing webcam: {e}")
            return False

    async def release(self):
        """Release the webcam resource."""
        if self.camera and CV2_AVAILABLE:
            try:
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, self.camera.release)
                logger.info(f"Webcam {self.webcam_index} released")
            except Exception as e:
                logger.error(f"Error releasing webcam: {e}")
        
        self.is_initialized = False
        self.camera = None

    @staticmethod
    def get_available_webcams() -> list[int]:
        """Get list of available webcam indices."""
        if not CV2_AVAILABLE:
            return []
        
        available = []
        for i in range(10):  # Check first 10 indices
            try:
                cap = cv2.VideoCapture(i)
                if cap.isOpened():
                    available.append(i)
                    cap.release()
            except Exception:
                continue
        
        return available if available else [0]  # Default to 0 if none found
