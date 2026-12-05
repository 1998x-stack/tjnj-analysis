"""Contract for regional yearbook download adapters."""
from pathlib import Path
from typing import Any, Protocol
from argparse import Namespace


class EditionDownloader(Protocol):
    def run(self) -> dict[str, Any]:
        """Archive one edition and return a machine-readable summary."""
        ...


class DownloaderFactory(Protocol):
    def __call__(self, year: int, output: Path, args: Namespace) -> EditionDownloader:
        """Use output/<edition>/ as the edition directory."""
        ...
