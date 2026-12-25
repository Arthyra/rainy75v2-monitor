"""Thin PyInstaller entry, deliberately no hardware access on import."""
from rainy75v2_monitor.portable import main

if __name__ == "__main__":
    raise SystemExit(main())
