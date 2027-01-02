"""Verify the private artifact before loading or sharing a CPU model."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Lock

FILE = Path(__file__).resolve().parents[2]/"outputs/imitation445/B-123/best.pt"
SHA = "b01402a2c1fc8de274ccf68f94a610b2298bbdea8b6fd70ecd91877e1469412a"
_lock = Lock()
_cached = None


class Unavailable(ValueError):
    pass


def weights():
    global _cached
    with _lock:
        try:
            stat = FILE.stat()
            stamp = (FILE, stat.st_size, stat.st_mtime_ns)
            if _cached and _cached[0] == stamp:
                return _cached[1]
            if stat.st_size != 500565:
                raise Unavailable("AI disabled. Restore the qualified B-123 checkpoint.")
            data = FILE.read_bytes()
        except OSError as exc:
            raise Unavailable("AI disabled. Missing or unreadable outputs/imitation445/B-123/best.pt.") from exc
        if sha256(data).hexdigest() != SHA:
            raise Unavailable("AI disabled. B-123 checkpoint integrity check failed.")
        try:
            from .model import load
            net = load(BytesIO(data))
            net.requires_grad_(False)
        except (ImportError, OSError) as exc:
            raise Unavailable("AI disabled. Install the optional PyTorch dependencies and restart.") from exc
        except Exception as exc:
            raise Unavailable("AI disabled. Cannot load B-123 with this PyTorch installation.") from exc
        _cached = stamp, net
        return net
