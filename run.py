"""Convenience launcher script (also used as PyInstaller entry point)."""

from ppt_watch_capture.app import main

if __name__ == "__main__":
    raise SystemExit(main())
