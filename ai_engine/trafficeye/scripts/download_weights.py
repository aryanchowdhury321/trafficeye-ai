"""Re-export download_weights for `python -m trafficeye.scripts.download_weights`."""

from scripts.download_weights import download_yolo_weights, main

__all__ = ["download_yolo_weights", "main"]

if __name__ == "__main__":
    main()
