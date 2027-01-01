"""Package only reviewed source from a clean FastAPI starter checkout."""
import hashlib
import io
import os
import sys
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
NAME = "fastapi-hours"

# No working directories, deliveries, user approvals or dependency trees.
SOURCES = {
    ".gitignore": "37cf87510590a5afee4c6ef2c50cbdbdd55a9f242f51cf0f32ed382132f0ed74",
    "LICENSE": "e50040d3e65743d8190ef804b93462ebbc8759d954a616d8d5dc54b27e5f6f7c",
    "run_worker.py": "1112f3635b8025a57a43af3c18a4788de53f586787526d1016516210d1191068",
    "finish_report.py": "47993dacb25bee210ca0a3f361673da8890dff11a52045f6c94ab30fe765e752",
    "handoff.py": "f25d33a85ae114c8ffb6f3273a4c13f3bb4d9d08e5a8daecd7273af4adb7d48d",
    "report_jobs/__init__.py": "85ee02e9fb0246beb41670e5996b1410a1c56e190e87611224b8434804641558",
    "report_jobs/jobs.py": "62c18e69218765022663183ab92f9c7481cdab4d19d2fa8bb42ae7094c6d0719",
    "report_jobs/routes.py": "9f59ba8544a050310fc09c73dc066a3768f1523e1fe790a63f21a5f78d5959df",
    "hours_trial/README.md": "929ab6cce6e5b81df362654ac2b83a852a1197e0e3292adf097ecbd350bdf954",
    "hours_trial/approved.json": "d519f80bdcfa227c52e128770b5fb1597693fce4a265ddb752e7ae21b4b2b57a",
    "hours_trial/hours.py": "0646dcaad5cf7503dc8b390ad448f675e380fad244c872bc43c4cdcad22eba1e",
    "hours_trial/calculation.py": "3db4caad5923611b434788b27a01fef26a26c205a72fd60983512d1b6802d880",
}


def build():
    output = io.BytesIO()
    with ZipFile(output, "w") as archive:
        for source, digest in SOURCES.items():
            path = ROOT / source
            if path.resolve() != path or not path.is_file() or path.stat().st_size > 65536:
                raise SystemExit(f"Check the original file {source}.")
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise SystemExit(f"Review changed source before packaging {source}.")
            target = source.removeprefix("hours_trial/")
            if target == "calculation.py":
                target = "report_jobs/calculation.py"
            entry = ZipInfo(f"{NAME}/{target}", (2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100600 << 16
            archive.writestr(entry, data)
    return output.getvalue()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Run python3 -ISB hours_trial/build.py NEW_OUTPUT_DIRECTORY")
    os.umask(0o077)
    target = Path(sys.argv[1])
    try:
        data = build()
        target.mkdir(mode=0o700)
        with (target / f"{NAME}.zip").open("xb") as f:
            f.write(data)
        line = f"{hashlib.sha256(data).hexdigest()}  {NAME}.zip\n"
        with (target / "SHA256SUMS").open("xb") as f:
            f.write(line.encode("ascii"))
    except OSError:
        raise SystemExit("Check the checkout and use a fresh output directory.") from None
    print(line, end="")
