"""CLI tool for previewing notification sounds.

Supports MP3, WAV, FLAC, OGG, AIFF formats.
"""

import argparse
import sys
from pathlib import Path


def main():
    """Preview a notification sound."""
    parser = argparse.ArgumentParser(
        description="Preview notification sounds with optional device selection",
        usage="sound-preview [options] <path-to-audio-file>"
    )
    parser.add_argument("audio_file", nargs="?", help="Path to audio file")
    parser.add_argument("--volume", type=float, default=1.0, help="Volume level (0.0 to 1.0)")
    parser.add_argument("--device", default="", help="Audio output device name")
    args = parser.parse_args()

    if not args.audio_file:
        parser.print_usage()
        sys.exit(1)

    sound_path = args.audio_file

    if not Path(sound_path).exists():
        print(f"Error: Sound file not found: {sound_path}", file=sys.stderr)
        sys.exit(1)

    if args.volume < 0.0 or args.volume > 1.0:
        print(f"Error: Volume must be between 0.0 and 1.0 (got {args.volume:.2f})", file=sys.stderr)
        sys.exit(1)

    volume_percent = int(args.volume * 100)
    if args.device:
        print(f"Playing: {Path(sound_path).name} (volume: {volume_percent}%, device: {args.device})")
    elif args.volume < 1.0:
        print(f"Playing: {Path(sound_path).name} (volume: {volume_percent}%)")
    else:
        print(f"Playing: {Path(sound_path).name}")

    from claude_notifications.internal.audio import new_player
    player = new_player(args.device, args.volume)
    try:
        player.play(sound_path)
        print("Playback completed")
    except Exception as e:
        print(f"Error playing sound: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        player.close()


if __name__ == "__main__":
    main()
