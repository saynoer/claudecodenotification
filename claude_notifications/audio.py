"""Audio playback for notifications using system tools (zero-dependency)."""
import os
import subprocess
import sys


def play_sound(sound_file: str, volume: int = 80) -> bool:
    """Play an audio file.

    Args:
        sound_file: Path to the audio file
        volume: Volume level (0-100)

    Returns:
        True if sound was played successfully, False otherwise.
    """
    if not os.path.exists(sound_file):
        return False

    if sys.platform == "win32":
        return _play_windows_file(sound_file)
    elif sys.platform == "darwin":
        return _play_macos_file(sound_file)
    else:
        return _play_linux_file(sound_file, volume)


def _play_windows_file(sound_file: str) -> bool:
    """Play audio file on Windows using PowerShell Media.SoundPlayer."""
    escaped_path = sound_file.replace("\\", "\\\\").replace("'", "''")
    ps_script = f'''
    $sound = New-Object Media.SoundPlayer("{escaped_path}")
    $sound.Play()
    '''
    try:
        subprocess.run(["powershell", "-Command", ps_script], capture_output=True, timeout=10)
        return True
    except Exception:
        return False


def _play_macos_file(sound_file: str) -> bool:
    """Play audio file on macOS using afplay."""
    try:
        subprocess.run(["/usr/bin/afplay", sound_file], capture_output=True, timeout=10)
        return True
    except Exception:
        return False


def _play_linux_file(sound_file: str, volume: int = 80) -> bool:
    """Play audio file on Linux using paplay, aplay, or ffplay."""
    ext = os.path.splitext(sound_file)[1].lower()

    # Try paplay first (PulseAudio)
    if ext in (".wav", ".ogg", ".mp3"):
        try:
            subprocess.run(["paplay", sound_file], capture_output=True, timeout=10)
            return True
        except Exception:
            pass

    # Try aplay (ALSA) for WAV
    if ext == ".wav":
        try:
            subprocess.run(["aplay", sound_file], capture_output=True, timeout=10)
            return True
        except Exception:
            pass

    # Try ffplay (FFmpeg)
    try:
        subprocess.run(
            ["ffplay", "-nodisp", "-autoexit", "-volume", str(volume), sound_file],
            capture_output=True,
            timeout=10,
        )
        return True
    except Exception:
        pass

    return False


def play_notification_sound(sound_type: str = "default") -> bool:
    """Play notification sound using system tools.

    Args:
        sound_type: Type of sound to play ("default", "success", "error")

    Returns:
        True if sound was played successfully, False otherwise.
    """
    if sys.platform == "win32":
        return _play_windows_sound(sound_type)
    elif sys.platform == "darwin":
        return _play_macos_sound(sound_type)
    else:
        return _play_linux_sound(sound_type)


def _play_windows_sound(sound_type: str) -> bool:
    """Play sound on Windows using PowerShell."""
    sounds = {
        "default": "SystemAsterisk",
        "success": "SystemNotification",
        "error": "SystemHand",
    }
    sound_name = sounds.get(sound_type, "SystemAsterisk")
    try:
        subprocess.run(
            ["powershell", "-Command", f"[System.Media.SystemSounds]{sound_name}.Play()"],
            capture_output=True,
            timeout=5
        )
        return True
    except Exception:
        return False


def _play_macos_sound(sound_type: str) -> bool:
    """Play sound on macOS using afplay."""
    sound_map = {
        "default": "Bottle",
        "success": "Bottle",
        "error": "Basso",
    }
    sound_name = sound_map.get(sound_type, "Bottle")
    try:
        subprocess.run(
            ["/usr/bin/afplay", f"/System/Library/Sounds/{sound_name}.aiff"],
            capture_output=True,
            timeout=5
        )
        return True
    except Exception:
        return False


def _play_linux_sound(sound_type: str) -> bool:
    """Play sound on Linux using paplay, aplay, or notify-send."""
    # Try paplay (PulseAudio)
    try:
        subprocess.run(
            ["paplay", "/usr/share/sounds/ubuntu/stereo/dialog-information.ogg"],
            capture_output=True,
            timeout=5
        )
        return True
    except Exception:
        pass

    # Try aplay (ALSA)
    try:
        subprocess.run(
            ["aplay", "/usr/share/sounds/alsa/Side_Right.wav"],
            capture_output=True,
            timeout=5
        )
        return True
    except Exception:
        pass

    # Fallback: use notify-send with sound hint
    try:
        subprocess.run(
            ["notify-send", "-h", "string:sound:message-new-instant"],
            capture_output=True,
            timeout=5
        )
        return True
    except Exception:
        return False
