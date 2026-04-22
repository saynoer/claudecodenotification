"""Session name generation utilities."""

import os
import re
from typing import Optional


# Lists for friendly name generation
ADJECTIVES = [
    "bold", "brave", "bright", "calm", "clever",
    "cool", "cosmic", "crisp", "daring", "eager",
    "fair", "fancy", "fast", "gentle", "glad",
    "grand", "happy", "kind", "lively", "lucky",
    "merry", "noble", "proud", "quick", "quiet",
    "rapid", "smart", "solid", "swift", "warm",
    "wise", "witty", "zesty", "agile", "alert",
]

NOUNS = [
    "bear", "bird", "cat", "deer", "eagle",
    "fish", "fox", "hawk", "lion", "owl",
    "star", "moon", "sun", "wind", "wave",
    "tree", "river", "mountain", "ocean", "cloud",
    "tiger", "wolf", "dragon", "phoenix", "falcon",
    "comet", "galaxy", "planet", "nova", "meteor",
    "forest", "canyon", "valley", "peak", "storm",
]


def generate_session_name(session_id: str) -> str:
    """Generate a friendly single-word name from a session ID (UUID).

    Returns a deterministic name like "cat" or "eagle".
    """
    if not session_id or session_id == "unknown":
        return "unknown"

    # Remove dashes and convert to lowercase
    clean_id = session_id.replace("-", "").lower()

    if len(clean_id) < 8:
        return "unknown"

    seed = clean_id[:8]

    # Combine adjectives and nouns into a single pool
    all_words = ADJECTIVES + NOUNS

    # Convert hex to decimal for array indexing
    index = hex_to_int(seed) % len(all_words)
    return all_words[index]


def generate_session_label(session_id: str) -> str:
    """Generate a friendly name with session ID prefix.

    Returns a string like "bold 06ddb8f7" for better session identification.
    """
    name = generate_session_name(session_id)
    if name == "unknown":
        return "unknown"

    # Extract first 8 chars of UUID (before first dash)
    prefix = session_id
    dash_idx = prefix.find("-")
    if dash_idx != -1:
        prefix = prefix[:dash_idx]
    if len(prefix) > 8:
        prefix = prefix[:8]

    return f"{name} {prefix}"


def hex_to_int(hex_str: str) -> int:
    """Convert hex string to int (takes first 6 characters for safety)."""
    if len(hex_str) > 6:
        hex_str = hex_str[:6]

    try:
        return int(hex_str, 16)
    except ValueError:
        return 0
