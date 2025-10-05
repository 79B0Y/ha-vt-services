"""macOS screenshot and webcam camera implementation."""

import asyncio
import logging
import tempfile
import subprocess
from pathlib import Path
from typing import Optional

from ..models import CameraConfig
from .webcam import WebcamCapture

logger = logging.getLogger(__name__)


class MacOSScreenCapture:
    """Handles macOS desktop screenshot capture."""

    def __init__(self, config: CameraConfig):
        self.config = config
        self.temp_file = Path(tempfile.gettempdir()) / "ha_virtual_cam.jpg"

    async def capture_screenshot(self) -> Optional[bytes]:
        """Capture a screenshot and return JPEG data."""
        try:
            # Build screencapture command
            cmd = ["screencapture", "-x", "-t", "jpg"]

            # Add display selection if specified
            if self.config.display_id > 1:
                cmd.extend(["-D", str(self.config.display_id)])

            # Add output file
            cmd.append(str(self.temp_file))

            # Execute screencapture command
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                logger.error(f"screencapture failed: {stderr.decode()}")
                return None

            # Read the captured image
            if self.temp_file.exists():
                with open(self.temp_file, 'rb') as f:
                    image_data = f.read()

                # Clean up temp file
                self.temp_file.unlink()

                logger.debug(f"Captured screenshot: {len(image_data)} bytes")
                return image_data
            else:
                logger.error("Screenshot file was not created")
                return None

        except subprocess.SubprocessError as e:
            logger.error(f"Error running screencapture: {e}")
            return None
        except FileNotFoundError:
            logger.error("screencapture command not found. Make sure you're running on macOS.")
            return None
        except Exception as e:
            logger.error(f"Unexpected error capturing screenshot: {e}")
            return None

    async def test_permissions(self) -> bool:
        """Test if screen recording permissions are available."""
        try:
            # Try to capture a test screenshot
            cmd = ["screencapture", "-x", "-t", "jpg", str(self.temp_file)]

            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await process.communicate()

            if process.returncode == 0 and self.temp_file.exists():
                # Clean up test file
                self.temp_file.unlink()
                logger.info("Screen recording permissions are available")
                return True
            else:
                logger.warning("Screen recording permissions may not be granted")
                logger.warning(f"screencapture stderr: {stderr.decode()}")
                return False

        except Exception as e:
            logger.error(f"Error testing screen recording permissions: {e}")
            return False

    def get_available_displays(self) -> list[int]:
        """Get list of available display IDs."""
        try:
            # Run screencapture -l to list displays
            result = subprocess.run(
                ["screencapture", "-l"],
                capture_output=True,
                text=True,
                check=True
            )

            displays = []
            for line in result.stdout.split('\n'):
                if 'Display' in line and 'id:' in line:
                    # Extract display ID from line like "Display 1: id:69734816"
                    try:
                        display_id = int(line.split('id:')[0].split('Display')[1].strip().rstrip(':'))
                        displays.append(display_id)
                    except (ValueError, IndexError):
                        continue

            return displays if displays else [1]  # Default to display 1

        except subprocess.SubprocessError:
            logger.warning("Could not list displays, defaulting to display 1")
            return [1]


class CameraManager:
    """Manages camera entities with screenshot and webcam support."""

    def __init__(self):
        self.cameras: dict = {}
        self.capture_tasks: dict = {}
        self.screen_capture = None
        self.webcams: dict = {}  # webcam_index -> WebcamCapture

    def add_camera(self, camera_handler, config: CameraConfig):
        """Add a camera entity."""
        camera_id = camera_handler.config.id
        self.cameras[camera_id] = {
            'handler': camera_handler,
            'source_type': camera_handler.config.camera_source or 'screenshot',
            'config': config
        }

        # Initialize appropriate capture source
        source_type = camera_handler.config.camera_source or 'screenshot'
        
        if source_type == 'webcam':
            webcam_index = config.webcam_index
            if webcam_index not in self.webcams:
                self.webcams[webcam_index] = WebcamCapture(webcam_index)
        else:
            if self.screen_capture is None:
                self.screen_capture = MacOSScreenCapture(config)

        # Start capture task for this camera
        if config.enabled:
            self.start_capture_task(camera_id, config.interval_seconds, source_type, config)

    def remove_camera(self, camera_id: str):
        """Remove a camera entity."""
        if camera_id in self.cameras:
            del self.cameras[camera_id]

        # Stop capture task
        self.stop_capture_task(camera_id)

    def start_capture_task(self, camera_id: str, interval_seconds: int, source_type: str, config: CameraConfig):
        """Start capture task for a camera (screenshot or webcam)."""
        if camera_id in self.capture_tasks:
            self.stop_capture_task(camera_id)

        async def capture_loop():
            while camera_id in self.cameras:
                try:
                    image_data = None
                    
                    if source_type == 'webcam':
                        # Capture from webcam
                        webcam_index = config.webcam_index
                        if webcam_index in self.webcams:
                            image_data = await self.webcams[webcam_index].capture_frame()
                    else:
                        # Capture screenshot
                        if self.screen_capture:
                            image_data = await self.screen_capture.capture_screenshot()

                    if image_data and camera_id in self.cameras:
                        # Publish image
                        camera_handler = self.cameras[camera_id]['handler']
                        await camera_handler.publish_image(image_data)

                    # Wait for next capture
                    await asyncio.sleep(interval_seconds)

                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"Error in capture loop for camera {camera_id} ({source_type}): {e}")
                    await asyncio.sleep(interval_seconds)

        task = asyncio.create_task(capture_loop())
        self.capture_tasks[camera_id] = task

    def stop_capture_task(self, camera_id: str):
        """Stop capture task for a camera."""
        if camera_id in self.capture_tasks:
            task = self.capture_tasks[camera_id]
            task.cancel()
            del self.capture_tasks[camera_id]

    async def test_permissions(self) -> bool:
        """Test screen recording permissions."""
        if self.screen_capture:
            return await self.screen_capture.test_permissions()
        return False

    def get_available_displays(self) -> list[int]:
        """Get available display IDs."""
        if self.screen_capture:
            return self.screen_capture.get_available_displays()
        return [1]

    async def shutdown(self):
        """Shutdown all camera tasks."""
        # Stop all capture tasks
        for camera_id in list(self.capture_tasks.keys()):
            self.stop_capture_task(camera_id)

        # Release all webcams
        for webcam in self.webcams.values():
            await webcam.release()
        
        self.webcams.clear()

        # Wait for tasks to complete
        if self.capture_tasks:
            await asyncio.gather(*self.capture_tasks.values(), return_exceptions=True)


# Global camera manager instance
camera_manager: Optional[CameraManager] = None

def get_camera_manager() -> CameraManager:
    """Get the global camera manager instance."""
    global camera_manager
    if camera_manager is None:
        camera_manager = CameraManager()
    return camera_manager