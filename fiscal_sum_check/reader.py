"""Read a saved Fiscal Data API file and parse its JSON, failing closed."""
import json
import os
import stat
from typing import Any, Dict, List, Tuple

MAX_BYTES = 400_000_000


class StopError(Exception):
    """A file that cannot be used at all. check is 'input' or 'json'."""

    def __init__(self, check: str, message: str) -> None:
        super().__init__(message)
        self.check = check
        self.message = message


class JsonNumber:
    """A bare JSON number. Amounts must be JSON strings, so this is never a value."""

    def __init__(self, text: str) -> None:
        self.text = text


def read_file(path: str, limit: int) -> bytes:
    """Read at most limit bytes of a regular file. Raises OSError otherwise."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("not a regular file")
        chunks = []
        size = 0
        while size < limit:
            chunk = os.read(fd, min(1 << 20, limit - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _no_repeat(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("repeated key")
        result[key] = value
    return result


def _no_constant(name: str) -> Any:
    raise ValueError("not a JSON value: " + name)


def parse(data: bytes) -> Any:
    """Parse UTF-8 JSON with no repeated keys, no NaN or Infinity, numbers kept as text."""
    if len(data) > MAX_BYTES:
        raise StopError("input", "the file is larger than 400,000,000 bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise StopError("json", "the file is not UTF-8") from None
    try:
        return json.loads(
            text,
            object_pairs_hook=_no_repeat,
            parse_int=JsonNumber,
            parse_float=JsonNumber,
            parse_constant=_no_constant,
        )
    except (ValueError, RecursionError):
        raise StopError("json", "the file is not valid JSON without repeated keys") from None
