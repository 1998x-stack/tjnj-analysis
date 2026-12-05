"""Only verified implementations are registered."""
from dataclasses import dataclass
from .base import DownloaderFactory
from .shanghai import Crawler


@dataclass(frozen=True)
class Region:
    name: str
    default_editions: tuple[int, ...]
    factory: DownloaderFactory


REGIONS: dict[str, Region] = {
    "shanghai": Region("上海", tuple(range(2026, 2020, -1)), Crawler),
}

PLANNED_REGIONS = {"beijing": "北京", "jiangxi": "江西", "china": "全国"}
