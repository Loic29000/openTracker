"""openTracker - poker HUD for Winamax tables."""

try:
    # Written by the release workflow from the tag ("v1.2.0" -> "1.2.0")
    from opentracker._build import VERSION as __version__
except ImportError:
    __version__ = "1.12.0"
