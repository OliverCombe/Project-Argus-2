"""ARGUS process startup policy for macOS and other POSIX hosts."""
import os


def private_creation():
    """Apply before starting worker threads. The mask lasts for this process."""
    os.umask(0o077)
