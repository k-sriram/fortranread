"""Generate type-model probes from the compiler's own kind catalogue."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .fixtures import PROGRAMS
from .runner import CompilerRunner, parse_protocol


def model_program(catalogue: dict[str, Any]) -> str:
    lines = [
        "program models",
        "use iso_fortran_env, only: int8, int32, int64",
        "implicit none",
    ]
    for kind in catalogue["integer_kinds"]:
        lines += [
            "block",
            f"integer(kind={kind}) :: x",
            f"print '(a,3(1x,i0))', 'integer_{kind}', storage_size(x), not(huge(x)), huge(x)",
            "end block",
        ]
    for kind in catalogue["real_kinds"]:
        lines += [
            "block",
            f"real(kind={kind}) :: x",
            f"print '(a,7(1x,i0))', 'real_{kind}', storage_size(x), radix(x), &",
            "digits(x), minexponent(x), maxexponent(x), precision(x), range(x)",
            f"print '(a,1x,es50.36e5)', 'real_{kind}_huge', huge(x)",
            f"print '(a,1x,es50.36e5)', 'real_{kind}_tiny', tiny(x)",
            "if (storage_size(x) == 32) then",
            f"print '(a,1x,z8.8)', 'real_{kind}_one_bits', transfer(1.0_{kind},0_int32)",
            "else if (storage_size(x) == 64) then",
            f"print '(a,1x,z16.16)', 'real_{kind}_one_bits', transfer(1.0_{kind},0_int64)",
            "end if",
            "end block",
        ]
    for kind in catalogue["logical_kinds"]:
        lines += [
            "block",
            f"logical(kind={kind}) :: value",
            f"integer(int8) :: data(storage_size(.true._{kind})/8)",
            "integer :: i",
            f"print '(a,1x,i0)', 'logical_{kind}', storage_size(value)",
            f"data=transfer(.true._{kind},data)",
            f"write(*,'(a,1x)',advance='no') 'logical_{kind}_true_hex'",
            "do i=1,size(data)",
            "write(*,'(z2.2)',advance='no') data(i)",
            "end do",
            "write(*,*)",
            f"data=transfer(.false._{kind},data)",
            f"write(*,'(a,1x)',advance='no') 'logical_{kind}_false_hex'",
            "do i=1,size(data)",
            "write(*,'(z2.2)',advance='no') data(i)",
            "end do",
            "write(*,*)",
            "end block",
        ]
    for kind in catalogue["character_kinds"]:
        lines += [
            "block",
            f"character(kind={kind},len=1) :: c",
            f"c=char(65,kind={kind})",
            f"print '(a,2(1x,i0))', 'character_{kind}', storage_size(c), iachar(c)",
            "end block",
        ]
    return "\n".join([*lines, "end program", ""])


def collect_models(
    runner: CompilerRunner, directory: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    work = directory / "catalogue"
    executable = runner.compile(PROGRAMS / "catalogue.f90", work)
    raw = parse_protocol(runner.run(executable, work))
    catalogue: dict[str, Any] = {}
    for key, value in raw.items():
        catalogue[key] = (
            [int(item) for item in value.split()]
            if key.endswith("_kinds")
            else int(value)
        )
    generated = directory / "models.f90"
    generated.parent.mkdir(parents=True, exist_ok=True)
    generated.write_text(model_program(catalogue), encoding="utf-8", newline="\n")
    work = directory / "models"
    executable = runner.compile(generated, work)
    raw_models = parse_protocol(runner.run(executable, work))
    models: dict[str, Any] = {"integer": {}, "real": {}, "logical": {}, "character": {}}
    for kind in catalogue["integer_kinds"]:
        size, low, high = raw_models[f"integer_{kind}"].split()
        models["integer"][str(kind)] = {
            "storage_bits": int(size),
            "minimum": low,
            "maximum": high,
        }
    keys = [
        "storage_bits",
        "radix",
        "digits",
        "min_exponent",
        "max_exponent",
        "decimal_precision",
        "decimal_range",
    ]
    for kind in catalogue["real_kinds"]:
        item = dict(
            zip(keys, map(int, raw_models[f"real_{kind}"].split()), strict=True)
        )
        item["huge_decimal"] = raw_models[f"real_{kind}_huge"]
        item["tiny_decimal"] = raw_models[f"real_{kind}_tiny"]
        if f"real_{kind}_one_bits" in raw_models:
            item["one_bits"] = raw_models[f"real_{kind}_one_bits"]
        models["real"][str(kind)] = item
    for kind in catalogue["logical_kinds"]:
        models["logical"][str(kind)] = {
            "storage_bits": int(raw_models[f"logical_{kind}"]),
            "true_hex": raw_models[f"logical_{kind}_true_hex"],
            "false_hex": raw_models[f"logical_{kind}_false_hex"],
        }
    for kind in catalogue["character_kinds"]:
        size, code = map(int, raw_models[f"character_{kind}"].split())
        models["character"][str(kind)] = {"unit_bits": size, "A_code": code}
    return catalogue, models
