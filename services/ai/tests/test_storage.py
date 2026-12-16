import hashlib
import io

import pytest

from app.documents.storage import FileTooLarge, LocalFileStore


def test_save_returns_size_and_hash_and_leaves_no_partial_file(tmp_path):
    store = LocalFileStore(tmp_path)
    data = b"hello world" * 1000

    size, digest = store.save("org/doc", io.BytesIO(data), max_bytes=10**6)

    assert size == len(data)
    assert digest == hashlib.sha256(data).hexdigest()
    assert store.path("org/doc").read_bytes() == data
    assert not list(tmp_path.rglob("*.part"))


def test_save_rejects_oversized_input_and_cleans_up(tmp_path):
    store = LocalFileStore(tmp_path)

    with pytest.raises(FileTooLarge):
        store.save("org/doc", io.BytesIO(b"x" * 100), max_bytes=10)

    assert not store.exists("org/doc")
    assert not list(tmp_path.rglob("*.part"))


def test_keys_cannot_escape_the_storage_root(tmp_path):
    store = LocalFileStore(tmp_path / "root")
    with pytest.raises(ValueError):
        store.path("../outside")
    with pytest.raises(ValueError):
        store.path("/etc/passwd")


def test_delete_is_idempotent(tmp_path):
    store = LocalFileStore(tmp_path)
    store.save("org/doc", io.BytesIO(b"data"), max_bytes=100)
    store.delete("org/doc")
    store.delete("org/doc")
    assert not store.exists("org/doc")
