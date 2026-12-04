"""Verify pinned dataset downloads before publishing them to the local cache."""

import gzip
import hashlib
import os
import urllib.request
from pathlib import Path
from tempfile import NamedTemporaryFile


def cache_path(filename: str) -> Path:
    root = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache")))
    return root / "genius-evals" / filename


def _fetch(source: str, *, gzip_compressed: bool) -> bytes:
    with urllib.request.urlopen(source, timeout=60) as response:
        data: bytes = response.read()
    if gzip_compressed:
        return gzip.decompress(data)
    return data


def _publish(data: bytes, *, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)


def download(
    *, source: str, sha256: str, destination: Path, gzip_compressed: bool = False
) -> bytes:
    if destination.exists():
        data = destination.read_bytes()
    else:
        data = _fetch(source, gzip_compressed=gzip_compressed)
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError("Dataset checksum mismatch")
    if not destination.exists():
        _publish(data, destination=destination)
    return data
