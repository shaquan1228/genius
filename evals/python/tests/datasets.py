"""Pinned downloads verify cached bytes and publish complete files atomically."""

import gzip
import hashlib
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest

from evals.python import datasets
from evals.python.datasets.humanevalplus import _cache_path, _download

DATA = b'{"task_id":"HumanEval/0"}\n'
DIGEST = hashlib.sha256(DATA).hexdigest()


def download_and_cache(tmp_path: Path) -> None:
    destination = tmp_path / "nested/dataset.jsonl"
    with patch("urllib.request.urlopen", return_value=BytesIO(gzip.compress(DATA))) as request:
        assert (
            _download(source="https://example.test/data.gz", sha256=DIGEST, destination=destination)
            == DATA
        )
        assert _download(source="unused", sha256=DIGEST, destination=destination) == DATA
    request.assert_called_once_with("https://example.test/data.gz", timeout=60)
    assert list(destination.parent.iterdir()) == [destination]


def corrupt_cache_is_not_redownloaded(tmp_path: Path) -> None:
    path = tmp_path / "cache"
    path.write_bytes(b"wrong")
    with patch("urllib.request.urlopen") as request, pytest.raises(ValueError, match="checksum"):
        _download(source="unused", sha256=DIGEST, destination=path)
    request.assert_not_called()


def corrupt_download_not_published(tmp_path: Path) -> None:
    path = tmp_path / "cache"
    with (
        patch("urllib.request.urlopen", return_value=BytesIO(gzip.compress(b"bad"))),
        pytest.raises(ValueError, match="checksum"),
    ):
        _download(source="url", sha256=DIGEST, destination=path)
    assert not path.exists()


def failed_atomic_publish_cleans_temporary_file(tmp_path: Path) -> None:
    with (
        patch("urllib.request.urlopen", return_value=BytesIO(gzip.compress(DATA))),
        patch.object(Path, "replace", side_effect=OSError("disk")),
        pytest.raises(OSError, match="disk"),
    ):
        _download(source="url", sha256=DIGEST, destination=tmp_path / "data")
    assert list(tmp_path.iterdir()) == []


def cache_path_uses_configured_xdg_root(monkeypatch: pytest.MonkeyPatch, *, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert _cache_path("abc") == tmp_path / "genius-evals/abc.jsonl"


def cache_path_defaults_to_home_cache(monkeypatch: pytest.MonkeyPatch, *, tmp_path: Path) -> None:
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert _cache_path("abc") == tmp_path / ".cache/genius-evals/abc.jsonl"


def clear_compiled_cache_preserves_live_snapshots() -> None:
    before = datasets.load_dataset()
    datasets.clear_cache()
    after = datasets.load_dataset()
    assert after is not before
    assert tuple(before.cases) == tuple(after.cases)
