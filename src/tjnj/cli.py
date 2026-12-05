"""Public CLI; data root is independent from implementation modules."""
import argparse
import json
import logging
from pathlib import Path

from .download.registry import REGIONS, PLANNED_REGIONS


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tjnj")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("regions", help="list supported and planned regions")
    download = commands.add_parser("download", help="download official yearbook files")
    download.add_argument("--region", choices=sorted(REGIONS), default="shanghai")
    download.add_argument("--years", nargs="+", type=int)
    download.add_argument("--data-dir", type=Path, default=Path("data"))
    download.add_argument("--delay", type=float, default=0.5)
    download.add_argument("--timeout", type=float, default=45)
    download.add_argument("--retries", type=int, default=3)
    download.add_argument("--refresh", action="store_true")
    download.add_argument("--no-archive", action="store_true")
    download.add_argument("--limit", type=int, default=0)
    args = parser.parse_args(argv)

    if args.command == "regions":
        print(json.dumps({
            "available": {k: v.name for k, v in REGIONS.items()},
            "planned": PLANNED_REGIONS,
        }, ensure_ascii=False, indent=2))
        return 0

    region = REGIONS[args.region]
    years = args.years or region.default_editions
    if (any(y < 1900 or y > 2100 for y in years)
            or args.delay < 0 or args.timeout <= 0
            or args.retries < 0 or args.limit < 0):
        download.error("invalid arguments")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    root = args.data_dir / args.region
    root.mkdir(parents=True, exist_ok=True)
    results = []
    for year in dict.fromkeys(years):
        result = region.factory(year, root, args).run()
        results.append(result)
        print(json.dumps(result, ensure_ascii=False))
    # Keep the latest run summary separate from edition-level manifests.
    path = root / "summary.json"
    temp = path.with_suffix(".json.part")
    temp.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)
    return 0 if all(r["status"] == "LINKED_CRAWL_OK" for r in results) else 2
