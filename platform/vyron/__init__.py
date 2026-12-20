"""VYRON-X AI command platform.

Pure-Python, standard-library only. It defines the typed command allowlist,
the independent safety gate, a simulated device for testing, and the HTTP,
WebSocket-free (SSE) dashboard and Telegram transports.

Nothing here touches real hardware. Hardware access is a device link
(see console_link.py) or the firmware itself.
"""

__version__ = "0.1.0"
