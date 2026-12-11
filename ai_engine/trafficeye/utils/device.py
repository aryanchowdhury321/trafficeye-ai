"""Compute device resolution (CUDA GPU vs CPU) and FP16 capability checks."""

import logging

logger = logging.getLogger(__name__)


def resolve_device(requested: str = "auto") -> str:
    """Resolve 'auto', 'cpu', or 'cuda:N' into an available PyTorch/Ultralytics device string."""
    req = requested.strip().lower()
    if req == "cpu":
        return "cpu"

    try:
        import torch

        if torch.cuda.is_available():
            if req == "auto":
                return "cuda:0"
            if req.startswith("cuda"):
                idx = int(req.split(":")[1]) if ":" in req else 0
                if idx < torch.cuda.device_count():
                    return f"cuda:{idx}"
                logger.warning("Requested %s unavailable; falling back to cuda:0", requested)
                return "cuda:0"
        elif req.startswith("cuda"):
            logger.warning("CUDA requested (%s) but no GPU available; falling back to cpu", req)
    except ImportError:
        logger.debug("torch not installed yet; defaulting device to cpu")

    return "cpu"


def supports_fp16(device: str, half_requested: bool = True) -> bool:
    """Return True only when FP16 is requested and device is a CUDA GPU."""
    return half_requested and device.startswith("cuda")
