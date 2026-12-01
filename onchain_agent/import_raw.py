"""Validate and copy incoming raw snapshots without replacing existing evidence."""

import os
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path

from .data_tools import DataError, Dataset, ROOT, parse_date, sha256


def import_raw(sources, data_dir=None):
    root = Path(data_dir or ROOT / "data").resolve()
    destination = root / "raw"
    destination.mkdir(parents=True, exist_ok=True)
    selected, duplicates = {}, []
    for directory in [destination, *map(Path, sources)]:
        directory = directory.resolve()
        if not directory.is_dir():
            raise DataError(f"Raw input directory does not exist: {directory}")
        for raw in sorted(directory.glob("events_*.ndjson")):
            day = raw.stem.removeprefix("events_")
            parse_date(day)
            status = directory / f"fetch_status_{day}.json"
            if not status.is_file():
                raise DataError(f"{day}: missing fetch status in {directory}", code="missing_fetch_status")
            for path in (raw, status):
                digest = sha256(path)
                if path.name in selected:
                    if digest != selected[path.name][1]:
                        raise DataError(f"Conflicting copies of {path.name}; no files imported.", code="conflicting_inputs")
                    if path != selected[path.name][0]:
                        duplicates.append(str(path))
                else:
                    selected[path.name] = (path, digest)
    dates = sorted(name[7:-7] for name in selected if name.startswith("events_"))
    if not dates:
        raise DataError("No events_YYYY-MM-DD.ndjson files found.")
    end = (parse_date(dates[-1]) + timedelta(days=1)).isoformat()
    created = []
    with tempfile.TemporaryDirectory(prefix=".raw-import-", dir=root) as temporary:
        stage = Path(temporary)
        (stage / "raw").mkdir()
        incoming = []
        for name, (source, digest) in selected.items():
            target, staged = destination / name, stage / "raw" / name
            if target.exists():
                if sha256(target) != digest:
                    raise DataError(f"Destination changed or conflicts: {name}")
                staged.symlink_to(target)
            else:
                shutil.copyfile(source, staged)
                if sha256(staged) != digest:
                    raise DataError(f"Input changed during import: {name}")
                incoming.append(name)
        result = Dataset(stage).get_data_quality(dates[0], end)
        if result["status"] != "ok":
            details = "; ".join(i["message"] for i in result["data_quality"]["issues"])
            raise DataError("Incoming dataset failed validation; no files imported: " + details)
        # Hard-link fully copied staging files on the same filesystem. link()
        # refuses to overwrite; a failure rolls back only files created here.
        try:
            for name in incoming:
                target = destination / name
                os.link(stage / "raw" / name, target)
                created.append(target)
        except BaseException:
            for target in created:
                if os.path.samefile(target, stage / "raw" / target.name):
                    target.unlink()
            raise
    return {"status": "ok", "first_date": dates[0], "end_exclusive": end, "days": len(dates),
            "created_files": [str(path) for path in created], "identical_duplicates": duplicates,
            "sources": [{"source": str(source), "destination": str(destination / name), "sha256": digest}
                        for name, (source, digest) in sorted(selected.items())],
            "data_quality": result["data_quality"],
            "note": "Sources preserved. This import validates data; it performs no model fitting or forecast scoring."}
