"""Resolve YOLO device: Apple MPS (M 系列), CUDA, or CPU."""

from __future__ import annotations


def resolve_device(device: str = "auto") -> str:
    """Return ultralytics-compatible device string."""
    choice = device.strip().lower()
    if choice not in ("auto", "mps", "cpu", "cuda"):
        return device

    if choice != "auto":
        if choice == "mps" and not _mps_available():
            print("Warning: MPS not available, falling back to CPU.")
            return "cpu"
        if choice == "cuda" and not _cuda_available():
            print("Warning: CUDA not available, falling back to CPU.")
            return "cpu"
        return "0" if choice == "cuda" else choice

    if _cuda_available():
        return "0"
    if _mps_available():
        return "mps"
    return "cpu"


def _mps_available() -> bool:
    try:
        import torch

        return bool(torch.backends.mps.is_available())
    except Exception:
        return False


def _cuda_available() -> bool:
    try:
        import torch

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def device_label(device: str) -> str:
    if device == "mps":
        return "Apple GPU (MPS / Metal)"
    if device in ("0", "cuda", "cuda:0") or device.startswith("cuda"):
        return f"NVIDIA GPU ({device})"
    return "CPU"


def resolve_with_mps_fallback(requested: str) -> str:
    """Prefer requested device; if MPS was requested but unavailable, use CPU."""
    device = resolve_device(requested)
    if requested.strip().lower() in ("mps", "auto") and device == "cpu" and _mps_available():
        return "mps"
    return device
