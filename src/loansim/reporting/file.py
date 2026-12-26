"""Atomic report export writes with explicit replacement control."""

import os
import tempfile
from pathlib import Path

from loansim.data.file_security import ensure_private_file


def write_export(path: Path, payload: bytes, *, replace_existing: bool = False) -> None:
    """Write a complete payload beside its destination before publishing it.

    Without replacement permission, an atomic hard link creates the destination
    only if it is still absent, including when another process races this call.
    """
    target = Path(path)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            ensure_private_file(temporary, newly_created=True)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if replace_existing:
            os.replace(temporary, target)
        else:
            os.link(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
