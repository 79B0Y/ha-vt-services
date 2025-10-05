"""Camera functionality for HA Virtual Devices."""

from .macos import MacOSScreenCapture, CameraManager, get_camera_manager

__all__ = [
    'MacOSScreenCapture',
    'CameraManager',
    'get_camera_manager',
]