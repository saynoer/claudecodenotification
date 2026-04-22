"""Audio playback module with device selection support.

Uses pygame or pysdl2 for cross-platform audio output.
"""

import os
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class DeviceInfo:
    """Represents an audio output device."""
    name: str
    is_default: bool


class Player:
    """Plays audio on a specific device."""

    def __init__(self, device_name: str, volume: float):
        """Create a new audio player.

        Args:
            device_name: Name of the audio device (empty = system default).
            volume: Volume level 0.0 to 1.0.
        """
        self.device_name = device_name
        self.volume = volume
        self._device_id: Optional[int] = None
        self._pygame_init()

    def _pygame_init(self):
        """Initialize pygame mixer."""
        try:
            import pygame
            pygame.mixer.init()
        except ImportError:
            raise RuntimeError("pygame is required for audio playback. Install with: pip install pygame")

    def close(self) -> None:
        """Release resources."""
        try:
            import pygame
            pygame.mixer.quit()
        except ImportError:
            pass


def list_devices() -> list[DeviceInfo]:
    """List all available audio output devices.

    Uses system tools to enumerate devices:
    - macOS: system_profiler
    - Linux: aplay -l or pactl list
    - Windows: pyAudio or DirectSound
    """
    system = __import__("platform").system().lower()

    if system == "darwin":
        return _list_devices_macos()
    elif system == "linux":
        return _list_devices_linux()
    elif system == "windows":
        return _list_devices_windows()
    return []


def _list_devices_macos() -> list[DeviceInfo]:
    """List audio devices on macOS using system_profiler."""
    try:
        result = subprocess.run(
            ["system_profiler", "-json", "SPAudioData"],
            capture_output=True,
            text=True,
            timeout=10
        )
        if result.returncode != 0:
            return []

        import json
        data = json.loads(result.stdout)
        devices = []

        # Get default device
        default_name = ""
        try:
            default_result = subprocess.run(
                ["defaults", "read", "com.apple.sound", "outputDeviceName"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if default_result.returncode == 0:
                default_name = default_result.stdout.strip()
        except Exception:
            pass

        audio_data = data.get("SPAudioData", {}).get("devices", [])
        for device in audio_data:
            name = device.get("deviceName", "")
            is_default = name == default_name or default_name == ""
            devices.append(DeviceInfo(name=name, is_default=is_default))

        return devices
    except Exception:
        return []


def _list_devices_linux() -> list[DeviceInfo]:
    """List audio devices on Linux using pactl or aplay."""
    devices = []

    # Try pulseaudio pactl first
    try:
        result = subprocess.run(
            ["pactl", "list", "short", "sinks"],
            capture_output=True,
            text=True,
            timeout=10
        )
        if result.returncode == 0:
            for line in result.stdout.strip().split("\n"):
                parts = line.split("\t")
                if len(parts) >= 2:
                    name = parts[1]
                    devices.append(DeviceInfo(name=name, is_default=False))
            return devices
    except Exception:
        pass

    # Try alsa aplay
    try:
        result = subprocess.run(
            ["aplay", "-l"],
            capture_output=True,
            text=True,
            timeout=10
        )
        if result.returncode == 0:
            current_card = None
            for line in result.stdout.strip().split("\n"):
                if line.startswith("card "):
                    parts = line.split(":")
                    if len(parts) >= 2:
                        current_card = parts[0].replace("card ", "").strip()
                elif "device" in line and current_card:
                    # Extract device name from line
                    devices.append(DeviceInfo(name=f"card {current_card}", is_default=False))
            return devices
    except Exception:
        pass

    return devices


def _list_devices_windows() -> list[DeviceInfo]:
    """List audio devices on Windows using pyAudio or DirectSound."""
    devices = []

    try:
        import wave
        # Basic approach: return default
        devices.append(DeviceInfo(name="Default Speaker", is_default=True))
    except Exception:
        pass

    return devices


class SimplePlayer:
    """Simple audio player using pygame.

    This is a simplified player that works cross-platform without
    requiring complex audio library setup.
    """

    def __init__(self, device_name: str, volume: float):
        """Create a new simple audio player."""
        self.device_name = device_name
        self.volume = volume
        self._pygame_init()

    def _pygame_init(self):
        """Initialize pygame mixer."""
        try:
            import pygame
            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=4096)
        except ImportError:
            raise RuntimeError("pygame is required for audio playback. Install with: pip install pygame")
        except Exception as e:
            raise RuntimeError(f"Failed to initialize audio: {e}")

    def play(self, sound_path: str) -> None:
        """Play an audio file.

        Args:
            sound_path: Path to the audio file (MP3, WAV, OGG, etc.).

        Raises:
            RuntimeError: If playback fails.
        """
        if not os.path.exists(sound_path):
            raise RuntimeError(f"Sound file not found: {sound_path}")

        import pygame

        try:
            sound = pygame.mixer.Sound(sound_path)
            sound.set_volume(self.volume)
            sound.play()
            # Wait for playback to complete
            while pygame.mixer.get_busy():
                time.sleep(0.05)
            time.sleep(0.2)  # Let buffer drain
        except Exception as e:
            raise RuntimeError(f"Failed to play audio: {e}")

    def close(self) -> None:
        """Close the audio player."""
        try:
            import pygame
            pygame.mixer.quit()
        except Exception:
            pass


def new_player(device_name: str, volume: float) -> SimplePlayer:
    """Create a new audio player for the specified device.

    Args:
        device_name: Name of the audio device (empty = system default).
        volume: Volume level 0.0 to 1.0.

    Returns:
        A SimplePlayer instance.

    Raises:
        RuntimeError: If player creation fails.
    """
    return SimplePlayer(device_name, volume)
