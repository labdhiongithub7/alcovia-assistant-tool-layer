"""Argument checks shared by the tools."""

from .errors import invalid


def required_text(args, key, limit):
    """A non-empty string argument, trimmed, with a length cap."""
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise invalid(f"{key} is required and cannot be empty")
    text = value.strip()
    if len(text) > limit:
        raise invalid(f"{key} is {len(text)} characters; the limit is {limit}")
    return text
