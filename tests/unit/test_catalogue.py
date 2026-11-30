import pytest

from tests.reference.runner import ReferenceError
from tools.catalogue_operations import parse_dump, resolve_source

DUMP = """
Namespace: A-Z: (INTEGER 4)
procedure name = demo
  symtree: 'n' || symbol: 'n'
    type spec : (INTEGER 4)
  symtree: 'values' || symbol: 'values'
    type spec : (REAL 8)
    Array spec:(1 [0] AS_EXPLICIT 1 20 )
  symtree: 'line' || symbol: 'line'
    type spec : (CHARACTER 15_8 1)
  code:
10 READ UNIT=95 FMT=-1
  TRANSFER demo:n
  TRANSFER demo:values(1:demo:n:1)
  DT_END END=20
  READ UNIT=demo:line FMT='(I3)'
  TRANSFER demo:n
  DT_END
"""


def source():
    return {
        "source_sha256": "0" * 64,
        "read_sites": [
            {
                "id": "example.f:10",
                "line": 10,
                "routine": "DEMO",
                "input_list": "N,(VALUES(I),I=1,N)",
                "form": "list",
                "resolved_format": "*",
                "unit_expression": "95",
                "control_list": ["95", "*", "END=20"],
            },
            {
                "id": "example.f:20",
                "line": 20,
                "routine": "DEMO",
                "input_list": "N",
                "form": "formatted",
                "resolved_format": "'(I3)'",
                "unit_expression": "LINE",
                "control_list": ["LINE", "'(I3)'"],
            },
        ],
    }


def test_semantic_symbols_arrays_dependencies_and_internal_units():
    parsed = parse_dump(DUMP)["DEMO"]
    assert parsed["symbols"]["line"]["length"] == 15
    assert parsed["symbols"]["values"]["declared_rank"] == 1
    values = parsed["reads"][0]["destinations"][1]
    assert values["type"] == "real" and values["kind"] == 8
    assert values["depends_on_earlier_destinations"] == ["n"]
    rows = resolve_source(source(), DUMP)
    assert rows[1]["source_kind"] == "internal-file"
    assert "dependent-input-list" in rows[0]["features"]


def test_inventory_count_or_transfer_mismatch_is_not_silently_accepted():
    broken = source()
    broken["read_sites"].pop()
    with pytest.raises(ReferenceError, match="counts disagree"):
        resolve_source(broken, DUMP)
    broken = source()
    broken["read_sites"][0]["input_list"] = "OTHER"
    with pytest.raises(ReferenceError, match="destination mismatch"):
        resolve_source(broken, DUMP)
    with pytest.raises(ReferenceError, match="Missing type"):
        parse_dump(DUMP.replace("TRANSFER demo:n", "TRANSFER demo:missing", 1))


def test_implied_do_bounds_preserve_earlier_destination_dependencies():
    text = DUMP.replace(
        "  TRANSFER demo:values(1:demo:n:1)",
        "  DO demo:i=1 demo:n 1\n    TRANSFER demo:values(demo:i)\n  END DO",
    )
    read = parse_dump(text)["DEMO"]["reads"][0]
    assert read["input_list_controls"][0]["depends_on_earlier_destinations"] == ["n"]
    assert read["destinations"][1]["depends_on_earlier_destinations"] == ["n"]
