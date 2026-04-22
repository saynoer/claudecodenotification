"""Sound discovery package for listing available notification sounds."""

import os
import glob
import sys
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class SoundInfo:
    """Discovered sound file."""
    name: str
    path: str
    format: str
    source: str
    description: str


DESCRIPTIONS = {
    "task-complete": "Triumphant completion chime",
    "review-complete": "Gentle notification tone",
    "question": "Attention-grabbing sound",
    "plan-ready": "Professional planning tone",
    "error": "Error alert sound",
    "Glass": "Crisp, clean chime",
    "Hero": "Triumphant fanfare",
    "Ping": "Subtle ping sound",
    "Pop": "Quick pop sound",
    "Purr": "Gentle purr",
    "Funk": "Distinctive funk groove",
    "Sosumi": "Pleasant notification",
    "Basso": "Deep bass sound",
    "Blow": "Breeze-like whoosh",
    "Frog": "Unique ribbit sound",
    "Submarine": "Sonar-like ping",
    "Bottle": "Cork pop sound",
    "Morse": "Morse code beeps",
    "Tink": "Light metallic sound",
}


def discover(plugin_root: str = "", include_built_in: bool = True, include_system: bool = True, max_system_depth: int = 5) -> List[SoundInfo]:
    """Scan for available sounds and return them grouped by source."""
    result = []

    if include_built_in:
        result.extend(_discover_built_in(plugin_root))

    if include_system:
        result.extend(_discover_system(max_system_depth))

    # Sort within each source group
    result.sort(key=lambda s: (s.source != "builtin", s.name))
    return result


def find_by_name(name: str, available: List[SoundInfo]) -> tuple:
    """Search for a sound by name with 3-level matching.

    Returns (SoundInfo, found).
    1. Exact match
    2. Case-insensitive match
    3. Prefix match (case-insensitive)
    """
    name_lower = name.lower()

    # Level 1: exact match (prefer built-in)
    sound, found = _find_prefer_built_in(available, lambda s: s.name == name)
    if found:
        return sound, True

    # Level 2: case-insensitive match
    sound, found = _find_prefer_built_in(available, lambda s: s.name.lower() == name_lower)
    if found:
        return sound, True

    # Level 3: prefix match
    sound, found = _find_prefer_built_in(available, lambda s: s.name.lower().startswith(name_lower))
    if found:
        return sound, True

    return SoundInfo(name=name), False


def _find_prefer_built_in(available: List[SoundInfo], match) -> tuple:
    """Find the first match, preferring built-in over system sources."""
    first_non_built_in = None
    for s in available:
        if match(s):
            if s.source == "builtin":
                return s, True
            if first_non_built_in is None:
                first_non_built_in = s
    if first_non_built_in is not None:
        return first_non_built_in, True
    return SoundInfo(name=""), False


def _find_sounds_directory(plugin_root: str) -> str:
    """Locate the plugin's sounds/ directory."""
    if plugin_root:
        path = os.path.join(plugin_root, "sounds")
        if os.path.isdir(path):
            return path

    # Try CLAUDE_PLUGIN_ROOT env
    root = os.environ.get("CLAUDE_PLUGIN_ROOT", "")
    if root:
        path = os.path.join(root, "sounds")
        if os.path.isdir(path):
            return path

    return ""


def _discover_built_in(plugin_root: str) -> List[SoundInfo]:
    """Scan the plugin's sounds/ directory for built-in MP3 files."""
    sounds_dir = _find_sounds_directory(plugin_root)
    if not sounds_dir:
        return []

    result = []
    for path in glob.glob(os.path.join(sounds_dir, "*.mp3")):
        name = os.path.splitext(os.path.basename(path))[0]
        result.append(SoundInfo(
            name=name,
            path=path,
            format="mp3",
            source="builtin",
            description=DESCRIPTIONS.get(name, ""),
        ))
    return result


def _discover_system(max_depth: int) -> List[SoundInfo]:
    """Scan platform-specific system sound directories."""
    if sys.platform == "darwin":
        return _discover_macos_sounds()
    elif sys.platform == "linux":
        return _discover_linux_sounds(max_depth)
    elif sys.platform == "win32":
        return _discover_windows_sounds()
    return []


def _discover_macos_sounds() -> List[SoundInfo]:
    """Find AIFF files in /System/Library/Sounds/."""
    sounds_dir = "/System/Library/Sounds"
    if not os.path.isdir(sounds_dir):
        return []

    result = []
    for path in glob.glob(os.path.join(sounds_dir, "*.aiff")):
        name = os.path.splitext(os.path.basename(path))[0]
        result.append(SoundInfo(
            name=name,
            path=path,
            format="aiff",
            source="system",
            description=DESCRIPTIONS.get(name, ""),
        ))
    return result


def _discover_linux_sounds(max_depth: int) -> List[SoundInfo]:
    """Walk /usr/share/sounds/ for OGG and WAV files."""
    base_dir = "/usr/share/sounds"
    if not os.path.isdir(base_dir):
        return []

    result = []
    for root, dirs, files in os.walk(base_dir):
        # Limit depth
        depth = root[len(base_dir):].count(os.sep)
        if depth >= max_depth:
            dirs.clear()
            continue

        for fname in files:
            ext = os.path.splitext(fname)[1].lower()
            if ext not in (".ogg", ".wav"):
                continue

            path = os.path.join(root, fname)
            name = os.path.splitext(fname)[0]
            result.append(SoundInfo(
                name=name,
                path=path,
                format=ext[1:],
                source="system",
                description=DESCRIPTIONS.get(name, ""),
            ))
    return result


def _discover_windows_sounds() -> List[SoundInfo]:
    """Find WAV files in %SYSTEMROOT%/Media/."""
    sys_root = os.environ.get("SYSTEMROOT", r"C:\Windows")
    sounds_dir = os.path.join(sys_root, "Media")
    if not os.path.isdir(sounds_dir):
        return []

    result = []
    for path in glob.glob(os.path.join(sounds_dir, "*.wav")):
        name = os.path.splitext(os.path.basename(path))[0]
        result.append(SoundInfo(
            name=name,
            path=path,
            format="wav",
            source="system",
            description=DESCRIPTIONS.get(name, ""),
        ))
    return result
