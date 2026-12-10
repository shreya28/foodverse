"""Convert NumPy scalars and arrays inside API payloads to plain Python values.

Some FastAPI versions serialise NumPy types and some don't (the deployed one doesn't), so every ML
endpoint passes its payload through `plain()` instead of relying on the framework."""

from typing import Any

import numpy as np


def plain(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [plain(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.generic):
        return obj.item()
    return obj
