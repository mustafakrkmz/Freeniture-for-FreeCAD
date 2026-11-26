class FurnitureError(RuntimeError):
    """Actionable user-facing error; technical details belong in logs."""


class ConnectionLost(FurnitureError):
    """FreeCAD/RPC is unreachable or did not answer; the model itself was not rejected."""
