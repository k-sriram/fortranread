"""Bind a manually selected qualification run to the checked-out release tag."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import check_release as release


def run_id(value):
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise argparse.ArgumentTypeError("run ID must be a positive decimal integer")
    return value


def validate_run(run, *, expected_run_id, repository, source):
    """Reject another source, workflow, repository or unsuccessful run."""
    release.require(
        str(run["id"]) == expected_run_id,
        "GitHub returned a different qualification run",
    )
    release.require(
        run["repository"]["full_name"] == repository
        and run["head_repository"]["full_name"] == repository,
        "qualification run belongs to another repository",
    )
    release.require(
        run["path"] == ".github/workflows/runtime.yml"
        and run["event"] in ("push", "workflow_dispatch"),
        "qualification must come from the Runtime portability workflow, outside a pull request",
    )
    release.require(
        run["head_sha"] == source["commit"],
        "qualification run is for a different source commit",
    )
    release.require(
        run["status"] == "completed" and run["conclusion"] == "success",
        "qualification run must have completed successfully",
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True, type=run_id)
    parser.add_argument(
        "--output", type=Path, default=ROOT / "build/publication/source-run.json"
    )
    args = parser.parse_args(argv)
    report = dict(status="failed", qualification_run_id=args.run_id)
    try:
        repository = os.environ["GITHUB_REPOSITORY"]
        _, version = release.distribution.project_metadata()
        source = release.source_identity(version, require_tag=True)
        ref = os.environ["GITHUB_REF"]
        release.require(
            ref == "refs/tags/" + source["expected_tag"],
            "select the release tag, not a branch, when running the publishing workflow",
        )
        request = Request(
            f"https://api.github.com/repos/{repository}/actions/runs/{args.run_id}",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                "User-Agent": "fortranread-release-check",
            },
        )
        with urlopen(request, timeout=30) as response:
            run = json.load(response)
        validate_run(
            run,
            expected_run_id=args.run_id,
            repository=repository,
            source=source,
        )
        report.update(
            status="passed",
            repository=repository,
            source=source,
            qualification_url=f"https://github.com/{repository}/actions/runs/{args.run_id}",
        )
    except Exception as error:
        report["error"] = f"{type(error).__name__}: {error}"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
