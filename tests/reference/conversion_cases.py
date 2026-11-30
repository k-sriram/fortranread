"""Exact input descriptions and transport for the standalone conversion probe."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT / "tests/reference/programs/conversion.f90"
FIXTURE = ROOT / "tests/fixtures/reference/conversion.json"


def case(
    identifier,
    text,
    *,
    family="real",
    kind=4,
    edit="LIST",
    width=None,
    digits=0,
    decimal="POINT",
    blank="NULL",
    rounding="PROCESSOR_DEFINED",
    pad="YES",
    length=0,
    oracle_text=None,
    expected=None,
    classification="language",
):
    result = {
        "id": identifier,
        "family": family,
        "kind": kind,
        "text": text,
        "edit": edit,
        "width": width,
        "digits": digits,
        "decimal": decimal,
        "blank": blank,
        "rounding": rounding,
        "pad": pad,
        "length": length,
        "classification": classification,
    }
    if oracle_text is not None:
        result["oracle_text"] = oracle_text
    if expected is not None:
        result["expected"] = expected
    return result


def write_inputs(cases, path):
    lines = []
    for item in cases:
        text = item.get("oracle_text", item["text"])
        width = item["width"]
        if width is None:
            width = (
                -1
                if item["edit"] == "A"
                else len(text) if item["edit"] != "LIST" else 0
            )
        lines.append(
            " ".join(
                str(value)
                for value in (
                    item["id"],
                    item["family"],
                    item["kind"],
                    item["edit"],
                    width,
                    item["digits"],
                    item["decimal"],
                    item["blank"],
                    item["rounding"],
                    item.get("pad", "YES"),
                    item["length"],
                    len(text),
                )
            )
        )
        lines.append(text.encode("latin-1").hex())
    path.write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
