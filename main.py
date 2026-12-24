"""Waraqa entry point. Keep this file light: worker processes re-import it."""
import sys

if __name__ == "__main__":
    import multiprocessing as mp
    mp.freeze_support()
    from sonic.boot import main
    sys.exit(main())
