"""Cross-platform audio playback using pygame."""

import os
import threading
import time
from dataclasses import dataclass
from typing import List, Optional

import pygame


@dataclass
class DeviceInfo:
    """Audio output device."""
    name: str
    is_default: bool


class Player:
    """Play audio on a specific device using pygame."""

    def __init__(self, device_name: str = "", volume: float = 1.0):
        self.device_name = device_name
        self.volume = volume
        self._initialized = False
        self._lock = threading.Lock()

        # Initialize pygame mixer
        try:
            if not pygame.get_init():
                pygame.init()
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            self._initialized = True
        except Exception as e:
            self._initialized = False

    def list_devices(self) -> List[DeviceInfo]:
        """Return all available audio output devices."""
        devices = []
        if not self._initialized:
            return devices

        try:
            pygame.init()
            if pygame.mixer.get_init():
                count = pygame.mixer.get_num_output_devices()
                for i in range(count):
                    name = pygame.mixer.get_output_device(i)
                    devices.append(DeviceInfo(
                        name=name,
                        is_default=(i == 0),
                    ))
        except Exception:
            pass

        return devices

    def play(self, sound_path: str) -> None:
        """Play an audio file."""
        if not self._initialized:
            raise RuntimeError("audio player not initialized")

        if not os.path.exists(sound_path):
            raise FileNotFoundError(f"sound file not found: {sound_path}")

        with self._lock:
            try:
                sound = pygame.mixer.Sound(sound_path)
                sound.set_volume(self.volume)
                sound.play()

                # Wait for playback to complete
                while pygame.mixer.get_busy():
                    time.sleep(0.05)

            except Exception as e:
                raise RuntimeError(f"failed to play audio: {e}")

    def close(self) -> None:
        """Release resources."""
        with self._lock:
            if self._initialized:
                try:
                    pygame.mixer.quit()
                except Exception:
                    pass
                self._initialized = False


def list_devices() -> List[DeviceInfo]:
    """List all available audio output devices."""
    player = Player()
    return player.list_devices()


def _init_audio() -> None:
    """Initialize pygame audio system."""
    try:
        if not pygame.get_init():
            pygame.init()
        if not pygame.mixer.get_init():
            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
    except Exception:
        pass
