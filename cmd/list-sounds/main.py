"""CLI tool to list available notification sounds.

Discovers built-in and system sounds, supports JSON output and playback.
"""

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path


# Sound descriptions
DESCRIPTIONS = {
    # Built-in sounds
    "task-complete": "Triumphant completion chime",
    "review-complete": "Gentle notification tone",
    "question": "Attention-grabbing sound",
    "plan-ready": "Professional planning tone",
    "error": "Error alert sound",
    # macOS system sounds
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


@dataclass
class SoundInfo:
    """Represents a discovered sound file."""
    name: str
    path: str
    format: str
    source: str
    description: str = ""


@dataclass
class DiscoverOptions:
    """Options for sound discovery."""
    plugin_root: str = ""
    include_built_in: bool = True
    include_system: bool = True
    max_system_depth: int = 5


def discover(opts: DiscoverOptions) -> list[SoundInfo]:
    """Scan for available sounds."""
    results = []

    if opts.include_built_in:
        results.extend(_discover_built_in(opts.plugin_root))

    if opts.include_system:
        results.extend(_discover_system(opts.max_system_depth))

    return results


def _discover_built_in(plugin_root: str) -> list[SoundInfo]:
    """Discover built-in sounds from plugin's sounds/ directory."""
    sounds_dir = _find_sounds_directory(plugin_root)
    if not sounds_dir:
        return []

    results = []
    for mp3_file in Path(sounds_dir).glob("*.mp3"):
        name = mp3_file.stem
        results.append(SoundInfo(
            name=name,
            path=str(mp3_file),
            format="mp3",
            source="builtin",
            description=DESCRIPTIONS.get(name, "")
        ))
    return results


def _discover_system(max_depth: int) -> list[SoundInfo]:
    """Discover system sounds."""
    import platform

    system = platform.system().lower()
    if system == "darwin":
        return _discover_macos_sounds()
    elif system == "linux":
        return _discover_linux_sounds(max_depth)
    elif system == "windows":
        return _discover_windows_sounds()
    return []


def _discover_macos_sounds() -> list[SoundInfo]:
    """Find AIFF files in /System/Library/Sounds/."""
    results = []
    for aiff_file in Path("/System/Library/Sounds").glob("*.aiff"):
        name = aiff_file.stem
        results.append(SoundInfo(
            name=name,
            path=str(aiff_file),
            format="aiff",
            source="system",
            description=DESCRIPTIONS.get(name, "")
        ))
    return results


def _discover_linux_sounds(max_depth: int) -> list[SoundInfo]:
    """Walk /usr/share/sounds/ for OGG and WAV files."""
    base_dir = Path("/usr/share/sounds")
    if not base_dir.exists():
        return []

    results = []
    base_depth = str(base_dir).count(os.sep)

    for path in base_dir.rglob("*"):
        if path.is_dir():
            continue
        ext = path.suffix.lower()
        if ext not in [".ogg", ".wav"]:
            continue

        current_depth = str(path).count(os.sep) - base_depth
        if current_depth >= max_depth:
            continue

        name = path.stem
        results.append(SoundInfo(
            name=name,
            path=str(path),
            format=ext[1:],
            source="system",
            description=DESCRIPTIONS.get(name, "")
        ))

    return results


def _discover_windows_sounds() -> list[SoundInfo]:
    """Find WAV files in %SYSTEMROOT%/Media/."""
    sys_root = os.getenv("SYSTEMROOT", "C:\\Windows")
    media_dir = Path(sys_root) / "Media"
    if not media_dir.exists():
        return []

    results = []
    for wav_file in media_dir.glob("*.wav"):
        name = wav_file.stem
        results.append(SoundInfo(
            name=name,
            path=str(wav_file),
            format="wav",
            source="system",
            description=DESCRIPTIONS.get(name, "")
        ))
    return results


def _find_sounds_directory(plugin_root: str) -> str:
    """Locate the plugin's sounds/ directory."""
    if plugin_root:
        dir_path = Path(plugin_root) / "sounds"
        if dir_path.is_dir():
            return str(dir_path)

    # Try relative to executable
    exe_dir = Path(sys.executable).parent.parent
    dir_path = exe_dir / "sounds"
    if dir_path.is_dir():
        return str(dir_path)

    # Try CLAUDE_PLUGIN_ROOT
    if root := os.getenv("CLAUDE_PLUGIN_ROOT"):
        dir_path = Path(root) / "sounds"
        if dir_path.is_dir():
            return str(dir_path)

    return ""


def find_by_name(name: str, available: list[SoundInfo]) -> tuple[SoundInfo, bool]:
    """Search for a sound by name with multi-level matching."""
    name_lower = name.lower()

    # Level 1: exact match
    for s in available:
        if s.name == name:
            return s, True

    # Level 2: case-insensitive
    for s in available:
        if s.name.lower() == name_lower:
            return s, True

    # Level 3: prefix match
    for s in available:
        if s.name.lower().startswith(name_lower):
            return s, True

    return SoundInfo("", "", "", "", ""), False


def get_plugin_root() -> str:
    """Get plugin root directory."""
    if root := os.getenv("CLAUDE_PLUGIN_ROOT"):
        return root

    exe = Path(sys.executable)
    exe_dir = exe.parent
    if exe_dir.name == "bin":
        return str(exe_dir.parent)
    return str(exe_dir.parent)


def main():
    """Main entry point for list-sounds."""
    import argparse

    parser = argparse.ArgumentParser(description="List available notification sounds")
    parser.add_argument("--play", metavar="NAME", help="Play a sound by name")
    parser.add_argument("--volume", type=float, default=0.3, help="Volume level (0.0 to 1.0)")
    parser.add_argument("--json", action="store_true", help="Output in JSON format")
    args = parser.parse_args()

    plugin_root = get_plugin_root()
    available = discover(DiscoverOptions(plugin_root=plugin_root))

    if args.play:
        sound, found = find_by_name(args.play, available)
        if not found:
            print(f'Error: sound "{args.play}" not found', file=sys.stderr)
            print("Available sounds:", file=sys.stderr)
            for s in available:
                print(f"  {s.name}", file=sys.stderr)
            sys.exit(1)

        volume_percent = int(args.volume * 100)
        print(f"Playing: {sound.name} (volume: {volume_percent}%)")

        from claude_notifications.internal.audio import new_player
        player = new_player("", args.volume)
        try:
            player.play(sound.path)
            print("Playback completed")
        except Exception as e:
            print(f"Error playing sound: {e}", file=sys.stderr)
            sys.exit(1)
        finally:
            player.close()
        return

    if args.json:
        output = [
            {"name": s.name, "path": s.path, "format": s.format, "source": s.source, "description": s.description}
            for s in available
        ]
        print(json.dumps(output, indent=2))
        return

    if not available:
        print("No sounds found.")
        sys.exit(0)

    # Group by source
    built_in = [s for s in available if s.source == "builtin"]
    system = [s for s in available if s.source == "system"]

    if built_in:
        print("Built-in sounds:")
        print()
        for s in built_in:
            desc = f" - {s.description}" if s.description else ""
            print(f"  {s.name}.{s.format}{desc}")

    if system:
        print()
        print("System sounds:")
        print()
        for s in system:
            desc = f" - {s.description}" if s.description else ""
            print(f"  {s.name}.{s.format}{desc}")

    print()
    print("To preview a sound:")
    print("  list-sounds --play <name>")
    print()
    print("To use a sound in config.json:")
    print('  {')
    print('    "statuses": {')
    print('      "task_complete": {')
    print('        "sound": "${CLAUDE_PLUGIN_ROOT}/sounds/task-complete.mp3"')
    print('      }')
    print('    }')
    print('  }')


if __name__ == "__main__":
    main()
