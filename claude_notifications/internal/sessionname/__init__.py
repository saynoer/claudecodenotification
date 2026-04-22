"""Session label generation."""

import hashlib


def GenerateSessionLabel(session_id: str) -> str:
    """Generate a human-readable session label from session ID.

    Uses a hash of the session ID to create a short, consistent label.
    """
    if not session_id or session_id == "unknown":
        return "unknown"

    # Create a short hash from session ID
    h = hashlib.sha256(session_id.encode()).hexdigest()

    # Take first 6 characters for the label
    # Use lowercase to match the Go version style
    return h[:6].lower()


# Alias for snake_case
generate_session_label = GenerateSessionLabel