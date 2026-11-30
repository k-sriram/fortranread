"""Resolve the development inventory with GNU Fortran's semantic dump.

This command is development tooling, not part of the runtime reader.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.reference.runner import ReferenceError, identify_compiler, sha256

AUDIT_FLAGS = (
    "-fno-automatic",
    "-fno-align-commons",
    "-ffixed-form",
    "-fcheck=mem",
    "-O3",
    "-Wall",
    "-fsyntax-only",
    "-fdump-fortran-original",
)


def parse_dump(text: str) -> dict:
    procedures = {}
    for namespace in re.split(r"(?m)^Namespace:", text)[1:]:
        match = re.search(r"(?m)^procedure name = (\w+)", namespace)
        if match is None:
            continue
        name = match.group(1).upper()
        symbols = {}
        code_start = re.search(r"(?m)^\s*code:\s*$", namespace)
        declarations = namespace[: code_start.start()] if code_start else namespace
        blocks = re.split(r"(?m)^\s*symtree: ", declarations)[1:]
        for block in blocks:
            symbol = re.match(r"'([^']+)'", block)
            spec = re.search(r"(?m)^\s*type spec : \((.*)\)$", block)
            if symbol is None or spec is None:
                continue
            words = spec.group(1)
            numeric = re.fullmatch(r"(INTEGER|REAL|LOGICAL|COMPLEX) (\d+)", words)
            character = re.fullmatch(r"CHARACTER (.+) (\d+)", words)
            if numeric:
                descriptor = {"type": numeric[1].lower(), "kind": int(numeric[2])}
            elif character:
                length = re.sub(r"_\d+$", "", character[1])
                descriptor = {
                    "type": "character",
                    "kind": int(character[2]),
                    "length": int(length) if length.isdecimal() else length,
                }
            else:
                continue
            array = re.search(r"Array spec:\((\d+) ([^\n]+)", block)
            descriptor["declared_rank"] = int(array[1]) if array else 0
            if array:
                descriptor["array_specification"] = array.group(0)
            symbols[symbol[1].lower()] = descriptor
        lines = namespace.splitlines()
        reads = []
        for i, line in enumerate(lines):
            if not re.search(r"\bREAD UNIT=", line):
                continue
            transfers = []
            controls = []
            loop_dependencies = []
            for body in lines[i + 1 :]:
                if re.search(r"\bDT_END\b", body):
                    break
                if re.search(r"\bEND DO\b", body):
                    if loop_dependencies:
                        loop_dependencies.pop()
                    continue
                if re.search(r"\bDO \w+:\w+=", body):
                    previous = {item["symbol"] for item in transfers}
                    references = set(re.findall(r"\b" + name.lower() + r":(\w+)", body))
                    dependencies = previous & references
                    loop_dependencies.append(dependencies)
                    controls.append(
                        {
                            "expression": body.strip(),
                            "depth": len(loop_dependencies),
                            "depends_on_earlier_destinations": sorted(dependencies),
                        }
                    )
                    continue
                transfer = re.search(r"\bTRANSFER (.*)$", body)
                if transfer:
                    expression = transfer[1]
                    variable = re.match(r"(\w+):(\w+)", expression)
                    if variable is None:
                        raise ReferenceError(
                            f"Unresolved transfer in {name}: {expression}"
                        )
                    symbol_name = variable[2].lower()
                    if symbol_name not in symbols:
                        raise ReferenceError(f"Missing type for {name}:{symbol_name}")
                    descriptor = dict(symbols[symbol_name])
                    descriptor.update({"symbol": symbol_name, "expression": expression})
                    if descriptor["type"] == "character":
                        if not isinstance(descriptor["length"], int):
                            raise ReferenceError(
                                f"Unresolved character length: {name}:{symbol_name}"
                            )
                        if descriptor["declared_rank"] == 0:
                            substring = re.fullmatch(
                                r"\((\d+):(\d+)\)", expression[variable.end() :]
                            )
                            if substring:
                                descriptor["declared_length"] = descriptor["length"]
                                descriptor["length"] = (
                                    int(substring[2]) - int(substring[1]) + 1
                                )
                    previous = {item["symbol"] for item in transfers}
                    references = set(
                        re.findall(
                            r"\b" + name.lower() + r":(\w+)",
                            expression[variable.end() :],
                        )
                    )
                    active = (
                        set().union(*loop_dependencies) if loop_dependencies else set()
                    )
                    descriptor["depends_on_earlier_destinations"] = sorted(
                        (previous & references) | active
                    )
                    transfers.append(descriptor)
            reads.append(
                {
                    "header": line.strip(),
                    "destinations": transfers,
                    "input_list_controls": controls,
                }
            )
        if reads:
            if name in procedures:
                raise ReferenceError(f"Duplicate procedure containing reads: {name}")
            procedures[name] = {"symbols": symbols, "reads": reads}
    return procedures


def features(site: dict, resolved: dict, source_kind: str) -> list[str]:
    result = {
        {
            "list": "list-directed",
            "formatted": "explicit-format",
            "unformatted": "sequential-unformatted",
        }[site["form"]],
        source_kind,
    }
    destinations = resolved["destinations"]
    if not destinations:
        result.add("empty-input-list")
    if len({(item["type"], item["kind"]) for item in destinations}) > 1:
        result.add("mixed-destinations")
    for item in destinations:
        result.add(item["type"])
        if item["declared_rank"]:
            result.add("array-destinations")
        if item["depends_on_earlier_destinations"]:
            result.add("dependent-input-list")
    if re.search(r",\s*\w+\s*=", site["input_list"], re.I):
        result.add("implied-do")
    if re.search(r"\(\s*\(", site["input_list"]) or any(
        item["depth"] > 1 for item in resolved["input_list_controls"]
    ):
        result.add("nested-implied-do")
    if site["form"] == "formatted":
        fmt = re.sub(r"(?i)^FORMAT\s*", "", site["resolved_format"].strip()).strip(
            "'\""
        )
        result.update("edit-" + item.upper() for item in re.findall(r"[A-Za-z]+", fmt))
    for control in site["control_list"]:
        if re.match(r"END\s*=", control, re.I):
            result.add("end-condition")
        if re.match(r"ERR\s*=", control, re.I):
            result.add("error-condition")
    return sorted(result)


def resolve_source(source: dict, dump: str) -> list[dict]:
    procedures = parse_dump(dump)
    grouped = defaultdict(list)
    for site in source["read_sites"]:
        grouped[site["routine"].upper()].append(site)
    expected_counts = {name: len(sites) for name, sites in grouped.items()}
    actual_counts = {name: len(value["reads"]) for name, value in procedures.items()}
    if expected_counts != actual_counts:
        raise ReferenceError(
            f"Inventory/compiler procedure counts disagree: {expected_counts!r} versus {actual_counts!r}"
        )
    rows = []
    for routine, sites in grouped.items():
        procedure = procedures[routine]
        for site, resolved in zip(sites, procedure["reads"], strict=True):
            header = resolved["header"]
            first = re.match(r"[A-Za-z][A-Za-z0-9_]*", site["input_list"].lstrip(" ("))
            if first and (
                not resolved["destinations"]
                or first[0].lower() != resolved["destinations"][0]["symbol"]
            ):
                raise ReferenceError(f"First destination mismatch at {site['id']}")
            if not first and resolved["destinations"]:
                raise ReferenceError(f"Empty-list mismatch at {site['id']}")
            expected_list = site["form"] == "list"
            if ("FMT=-1" in header) != expected_list or (
                site["form"] == "unformatted" and "FMT=" in header
            ):
                raise ReferenceError(
                    f"Read order/form mismatch at {site['id']}: {header}"
                )
            if site["form"] == "formatted" and "format_expression" in site:
                actual_format = header.split(" FMT=", 1)[1]
                normalize = (
                    lambda value: re.sub(r"\s+", "", value).upper().replace('"', "'")
                )
                if normalize(actual_format) != normalize(site["format_expression"]):
                    raise ReferenceError(f"Format mismatch at {site['id']}")
            unit = re.search(r"UNIT=([^ ]+)", header)[1]
            unit_name = re.match(r"\w+:(\w+)", unit)
            unit_descriptor = (
                procedure["symbols"].get(unit_name[1]) if unit_name else None
            )
            source_kind = (
                "internal-file"
                if unit_descriptor and unit_descriptor["type"] == "character"
                else "external-file"
            )
            questions = []
            if site["form"] == "unformatted" and site["unit_expression"] == "53":
                questions.append(
                    "The unformatted branch uses an implicit or externally prepared unit. "
                    "The explicit OPEN in this routine is in the formatted branch; "
                    "establish the unformatted connection/reachability for source-path regression."
                )
            rows.append(
                {
                    "id": site["id"],
                    "routine": routine,
                    "line": site["line"],
                    "source_sha256": source["source_sha256"],
                    "input_list": site["input_list"],
                    "format": site["resolved_format"],
                    "form": site["form"],
                    "source_kind": source_kind,
                    "unit_expression": site["unit_expression"],
                    "compiler_unit": unit,
                    "compiler_read": header,
                    "unit_descriptor": unit_descriptor,
                    "destinations": resolved["destinations"],
                    "input_list_controls": resolved["input_list_controls"],
                    "features": features(site, resolved, source_kind),
                    "requirements_status": "compiler-resolved",
                    "api_mapping_status": "pending-M5-M7",
                    "regression_status": "pending-M8",
                    "connection_questions": questions,
                }
            )
    return sorted(rows, key=lambda item: item["line"])


def catalogue(
    inventory: Path, output: Path, compiler_name: str, overrides: dict[str, str]
) -> dict:
    compiler = identify_compiler(compiler_name)
    compiler.require_reference()
    inventory_data = json.loads(inventory.read_text(encoding="utf-8"))
    all_rows = []
    provenance = []
    with tempfile.TemporaryDirectory(prefix="fortranread-source-audit-") as temporary:
        work = Path(temporary)
        for source in inventory_data["sources"]:
            filename = Path(source["path"]).name
            path = Path(overrides.get(filename, source["path"])).resolve()
            if not path.is_file() or sha256(path) != source["source_sha256"]:
                raise ReferenceError(f"Source missing or hash changed: {path}")
            for include in source["includes"]:
                included = path.parent / include["name"]
                if not included.is_file() or sha256(included) != include["sha256"]:
                    raise ReferenceError(f"Include missing or hash changed: {included}")
            command = [
                compiler.executable,
                *AUDIT_FLAGS,
                "-I",
                str(path.parent),
                str(path),
            ]
            dump_path = work / (filename + ".dump")
            error_path = work / (filename + ".stderr")
            try:
                with dump_path.open("wb") as out, error_path.open("wb") as err:
                    process = subprocess.run(
                        command,
                        cwd=work,
                        stdout=out,
                        stderr=err,
                        timeout=60,
                        check=False,
                    )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise ReferenceError(
                    f"Source audit failed for {filename}: {exc}"
                ) from exc
            diagnostics = error_path.read_text(encoding="utf-8", errors="replace")
            if process.returncode:
                raise ReferenceError(
                    f"Source audit exited {process.returncode}: {diagnostics[-6000:]}"
                )
            rows = resolve_source(
                source, dump_path.read_text(encoding="utf-8", errors="replace")
            )
            if sha256(path) != source["source_sha256"] or any(
                sha256(path.parent / item["name"]) != item["sha256"]
                for item in source["includes"]
            ):
                raise ReferenceError(
                    f"Source or include changed during audit: {filename}"
                )
            all_rows.extend(rows)
            provenance.append(
                {
                    "source": filename,
                    "source_sha256": sha256(path),
                    "include_sha256": {
                        item["name"]: item["sha256"] for item in source["includes"]
                    },
                    "argv": command,
                    "syntax_check_returncode": process.returncode,
                    "dump_sha256": sha256(dump_path),
                    "diagnostics_sha256": sha256(error_path),
                    "warning_count": diagnostics.count("Warning:"),
                    "read_count": len(rows),
                }
            )
    required: dict[str, set] = defaultdict(set)
    lengths = set()
    counts = Counter()
    for row in all_rows:
        counts.update(row["features"])
        for item in row["destinations"]:
            required[item["type"]].add(item["kind"])
            if item["type"] == "character":
                lengths.add(item["length"])
    result = {
        "schema_version": 1,
        "status": "requirements-resolved-not-reader-validated",
        "compiler": compiler.as_dict(),
        "method": "GNU Fortran semantic symbols and per-procedure READ/TRANSFER order, checked against the frozen inventory.",
        "inventory_sha256": sha256(inventory),
        "required_kinds": {
            name: sorted(kinds) for name, kinds in sorted(required.items())
        },
        "required_character_lengths": sorted(lengths),
        "feature_counts": dict(sorted(counts.items())),
        "statement_count": len(all_rows),
        "compiler_resolved_statement_count": len(all_rows),
        "provenance": provenance,
        "operations": all_rows,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inventory", type=Path, default=ROOT / "docs/audit/phase1-read-inventory.json"
    )
    parser.add_argument(
        "--output", type=Path, default=ROOT / "build/operation-requirements.json"
    )
    parser.add_argument("--compiler", default="gfortran")
    parser.add_argument(
        "--source", action="append", default=[], metavar="FILENAME=PATH"
    )
    args = parser.parse_args(argv)
    try:
        overrides = {}
        for item in args.source:
            key, separator, value = item.partition("=")
            if not separator or not key or not value:
                raise ReferenceError("--source requires FILENAME=PATH")
            overrides[key] = value
        result = catalogue(args.inventory, args.output, args.compiler, overrides)
    except ReferenceError as exc:
        parser.exit(1, f"Operation catalogue failed: {exc}\n")
    print(
        f"Resolved {result['statement_count']} read locations; required kinds: {result['required_kinds']}"
    )
    print(f"Character lengths: {result['required_character_lengths']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
