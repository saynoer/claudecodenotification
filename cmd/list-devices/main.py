"""CLI tool to list available audio output devices.

Used to find device names for the audioDevice config option.
"""

import sys

from claude_notifications.internal.audio import list_devices


def main():
    """List available audio output devices."""
    devices = list_devices()

    if not devices:
        print("No audio output devices found.")
        sys.exit(0)

    print("Available audio output devices:")
    print()

    for i, dev in enumerate(devices):
        default_marker = " (default)" if dev.is_default else ""
        print(f"  {i}: {dev.name}{default_marker}")

    print()
    print("To use a specific device, add to config.json:")
    print('  {')
    print('    "notifications": {')
    print('      "desktop": {')
    print('        "audioDevice": "DEVICE_NAME"')
    print('      }')
    print('    }')
    print('  }')


if __name__ == "__main__":
    main()
