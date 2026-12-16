import hashlib
import os
from pathlib import Path
from typing import BinaryIO

from fastapi import Depends

from ..config import Settings, get_settings

CHUNK_BYTES = 1024 * 1024


class FileTooLarge(Exception):
    pass


class LocalFileStore:
    """Stores uploads on the local filesystem under an opaque key (<org_id>/<document_id>).

    The user's filename is never part of a path, which rules out path traversal. The same
    interface can later be implemented for S3-compatible storage.
    """

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def path(self, key: str) -> Path:
        candidate = (self._root / key).resolve()
        if self._root not in candidate.parents:
            raise ValueError("Storage key escapes the storage root")
        return candidate

    def save(self, key: str, stream: BinaryIO, max_bytes: int) -> tuple[int, str]:
        """Write the stream to disk. Returns (size_bytes, sha256). Raises FileTooLarge."""
        destination = self.path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        partial = destination.with_name(destination.name + ".part")
        digest = hashlib.sha256()
        size = 0
        try:
            with partial.open("wb") as out:
                while chunk := stream.read(CHUNK_BYTES):
                    size += len(chunk)
                    if size > max_bytes:
                        raise FileTooLarge()
                    digest.update(chunk)
                    out.write(chunk)
            os.replace(partial, destination)  # atomic: readers never see half a file
        except BaseException:
            partial.unlink(missing_ok=True)
            raise
        return size, digest.hexdigest()

    def exists(self, key: str) -> bool:
        return self.path(key).is_file()

    def delete(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)


def get_file_store(settings: Settings = Depends(get_settings)) -> LocalFileStore:
    return LocalFileStore(Path(settings.storage_dir))
