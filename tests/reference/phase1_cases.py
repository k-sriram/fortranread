"""Executable development mappings for the frozen source inventory.

This deliberately handles the audited input-list grammar, not arbitrary Fortran.
The installed library never imports it or parses Fortran source.
"""

from __future__ import annotations

import ast
import copy
import json
import re
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOGUE = ROOT / "docs/coverage/phase1-operations.json"
FIXTURE = ROOT / "tests/fixtures/reference/phase1.json"


def witness_rows(rows):
    result = list(rows)
    for row in rows:
        if "dependent-input-list" not in row["features"]:
            continue
        names = {
            name
            for item in row["destinations"]
            for name in item["depends_on_earlier_destinations"]
        }
        for count in (0, 1):
            variant = copy.deepcopy(row)
            variant["id"] += "::zero" if count == 0 else "::one"
            variant["witness_initial"] = (
                {"ion0": 2, "ion1": 1 + count}
                if names == {"ion0", "ion1"}
                else {name: count for name in names}
            )
            result.append(variant)
    return result


def split_items(text):
    depth = 0
    start = 0
    items = []
    for index, char in enumerate(text):
        depth += (char == "(") - (char == ")")
        if char == "," and depth == 0:
            items.append(text[start:index].strip())
            start = index + 1
    if text[start:].strip():
        items.append(text[start:].strip())
    if depth:
        raise ValueError("unbalanced audited input list")
    return items


def operation(row):
    """Preserve scalar transfer expressions and every implied-DO bound."""
    descriptors = {item["symbol"]: item for item in row["destinations"]}
    fields = []
    groups = []

    def parse(text):
        body = []
        for item in split_items(text):
            if item.startswith("("):
                parts = split_items(item[1:-1])
                control = next(
                    index
                    for index, part in enumerate(parts)
                    if re.match(r"^\w+\s*=", part)
                )
                index, start = parts[control].split("=", 1)
                bounds = parts[control + 1 :]
                if len(bounds) not in (1, 2):
                    raise ValueError("unexpected audited implied-DO bounds")
                node = dict(
                    repeat=f"g{len(groups)}",
                    index=index.strip().lower(),
                    start=start.strip().lower(),
                    stop=bounds[0].lower(),
                    step=bounds[1].lower() if len(bounds) == 2 else "1",
                )
                groups.append(node)
                node["body"] = parse(",".join(parts[:control]))
            else:
                symbol = re.match(r"\w+", item)[0].lower()
                declared = descriptors[symbol]
                node = dict(
                    field=f"v{len(fields)}",
                    symbol=symbol,
                    expression=re.sub(r"\s+", "", item.lower()),
                    type=declared["type"],
                    kind=declared["kind"],
                )
                if "length" in declared:
                    node["length"] = declared["length"]
                fields.append(node)
            body.append(node)
        return body

    plan = parse(row["input_list"])
    fmt = row["format"]
    if row["form"] == "formatted":
        fmt = re.sub(r"(?i)^\s*format\s*", "", fmt).strip().strip("'\"").upper()
        fmt = re.sub(r"\s+", "", fmt)
    else:
        fmt = "*" if row["form"] == "list" else None
    return dict(
        source=row["source_kind"],
        form="unformatted" if fmt is None else "formatted",
        format=fmt,
        internal_length=(
            row["unit_descriptor"]["length"]
            if row["source_kind"] == "internal-file"
            else None
        ),
        plan=plan,
    )


def walk(nodes):
    for node in nodes:
        yield node
        if "repeat" in node:
            yield from walk(node["body"])


def declarations(spec):
    """Use small bounded arrays; external scientific state is an explicit witness."""
    symbols = {}
    for node in walk(spec["plan"]):
        if "field" in node:
            expression = node["expression"]
            rank = (
                len(split_items(expression[expression.index("(") + 1 : -1]))
                if "(" in expression
                else 0
            )
            declared = {
                key: node[key] for key in ("type", "kind", "length") if key in node
            }
            declared["rank"] = rank
            if node["symbol"] in symbols and symbols[node["symbol"]] != declared:
                raise ValueError("inconsistent repeated destination")
            symbols[node["symbol"]] = declared
    for node in walk(spec["plan"]):
        texts = (
            [node["start"], node["stop"], node["step"], node["index"]]
            if "repeat" in node
            else (
                [node["expression"].split("(", 1)[1][:-1]]
                if "(" in node["expression"]
                else []
            )
        )
        for text in texts:
            for name in re.findall(r"[a-z]\w*", text):
                if name in ("min", "max") or name in symbols:
                    continue
                call = re.search(r"\b" + name + r"\(([^()]*)\)", text)
                symbols[name] = dict(
                    type="integer",
                    kind=4,
                    rank=len(split_items(call[1])) if call else 0,
                )
    return symbols


def evaluate(expression, context, earlier, symbols):
    """Evaluate the small integer bound grammar using only defined prior fields."""

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return node.value
        if isinstance(node, ast.Name):
            if node.id in earlier:
                return context[earlier[node.id]]
            return 2  # External state is set explicitly to two in the native witness.
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return int(left / right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in ("min", "max"):
                values = [visit(arg) for arg in node.args]
                return min(values) if node.func.id == "min" else max(values)
            if node.func.id in symbols and symbols[node.func.id]["rank"]:
                return 2  # Externally supplied array-bound element.
        raise ValueError(f"unsupported audited integer bound: {expression}")

    return visit(ast.parse(expression, mode="eval").body)


def read_plan(spec):
    from fortranread import Character, Field, Integer, Logical, ReadPlan, Real, Repeat

    symbols = declarations(spec)
    earlier = {}
    types = {
        "character": Character,
        "integer": Integer,
        "logical": Logical,
        "real": Real,
    }

    def build(nodes):
        items = []
        for node in nodes:
            if "field" in node:
                descriptor = (
                    Character(node["length"], kind=node["kind"])
                    if node["type"] == "character"
                    else types[node["type"]](node["kind"])
                )
                items.append(Field(node["field"], descriptor))
                earlier[node["symbol"]] = node["field"]
            else:
                scope = dict(earlier)

                def count(context, node=node, scope=scope):
                    start, stop, step = [
                        evaluate(node[key], context, scope, symbols)
                        for key in ("start", "stop", "step")
                    ]
                    return len(range(start, stop + (1 if step > 0 else -1), step))

                items.append(Repeat(node["repeat"], build(node["body"]), count))
        return ReadPlan(*items)

    return build(spec["plan"])


def encode(destination):
    if destination.type.family == "real":
        return destination.real.bits
    if destination.type.family == "character":
        return "hex:" + destination.value.encode("latin-1").hex().upper()
    if destination.type.family == "logical":
        return "T" if destination.value else "F"
    return str(destination.value)


def python_observation(spec, data, *, profile=None):
    from fortranread import Character, FortranReader, Integer, IOCondition

    reader = (
        FortranReader.internal(data.decode("latin-1"), profile=profile)
        if spec["source"] == "internal-file"
        else FortranReader.from_stream(
            BytesIO(data), profile=profile, form=spec["form"]
        )
    )
    with reader:
        result = reader.execute(read_plan(spec), format=spec["format"])
        observed = {"condition": result.condition.value}
        if result.condition is IOCondition.OK:
            observed.update(
                {
                    f"value_{index}": encode(value)
                    for index, value in enumerate(result.destinations, 1)
                }
            )
            if spec["source"] == "internal-file":
                again = reader.execute(read_plan(spec), format=spec["format"])
                observed["next_condition"] = again.condition.value
            else:
                after = (
                    reader.read_result(Integer(), format=None)
                    if spec["form"] == "unformatted"
                    else reader.read_result(Character(4), format="(A4)")
                )
                observed["next_condition"] = after.condition.value
                if after.condition is IOCondition.OK:
                    observed["next_value"] = encode(after.destinations[0])
        return observed


def native_program(rows):
    """Generate small native witnesses retaining each original input expression."""
    lines = [
        "program phase1_probe",
        "use iso_fortran_env",
        "implicit none",
        "character(1024) :: directory",
        "call get_command_argument(1,directory)",
    ]
    lines += [f"call witness_{index}(directory)" for index in range(len(rows))]
    lines += ["contains"]
    for case_index, row in enumerate(rows):
        spec = operation(row)
        symbols = declarations(spec)
        indices = ["probe_u", "probe_ios", "probe_index"]
        uses_char = any(node.get("type") == "character" for node in walk(spec["plan"]))
        uses_array_real = any(
            value["type"] == "real" and value["rank"] for value in symbols.values()
        )
        if (
            uses_char
            or uses_array_real
            or spec["source"] != "internal-file"
            and spec["form"] == "formatted"
        ):
            indices.append("probe_j")
        if spec["form"] == "unformatted":
            indices.append("probe_next")
        lines += [
            f"subroutine witness_{case_index}(directory)",
            "character(*) :: directory",
            "integer :: " + ", ".join(indices),
            "character(512) :: probe_message",
        ]
        if spec["source"] != "internal-file" and spec["form"] == "formatted":
            lines += ["character(4) :: probe_text"]
        if spec["source"] == "internal-file":
            lines += [f"character({spec['internal_length']}) :: probe_buffer"]
        for name, declared in symbols.items():
            typename = (
                f"character(len={declared['length']},kind={declared['kind']})"
                if declared["type"] == "character"
                else f"{declared['type']}(kind={declared['kind']})"
            )
            dims = (
                "(" + ",".join(["0:12"] * declared["rank"]) + ")"
                if declared["rank"]
                else ""
            )
            lines += [f"{typename} :: {name}{dims}"]
        for index, (name, declared) in enumerate(symbols.items()):
            if declared["type"] == "real":
                scalar = f"{index + 1}.25_{declared['kind']}"
                if declared["rank"]:
                    scalar = f"reshape([(real(probe_j,kind={declared['kind']})/4,probe_j=1,size({name}))],shape({name}))"
            elif declared["type"] == "character":
                scalar = repr("Abcdefghij"[: declared["length"]])
            elif declared["type"] == "logical":
                scalar = ".true."
            else:
                scalar = str(row.get("witness_initial", {}).get(name, 2))
            lines += [f"{name} = {scalar}"]
        fmt = spec["format"]
        fmt_arg = "*" if fmt == "*" else "'" + fmt + "'" if fmt else None
        filename = f"/case_{case_index}.dat"
        if spec["source"] == "internal-file":
            unit = "probe_buffer"
        else:
            unit = "probe_u"
            lines += [
                f"open(newunit=probe_u,file=trim(directory)//'{filename}',status='replace',form='{spec['form']}')"
            ]
        items = ", &\n  & ".join(split_items(row["input_list"]))
        suffix = (" &\n  & " + items) if items else ""
        control = unit + (",fmt=" + fmt_arg if fmt_arg else "")
        write_control = control + (",delim='quote'" if fmt == "*" else "")
        lines += [
            f"write({write_control},iostat=probe_ios){suffix}",
            "if(probe_ios/=0) error stop 'witness write failed'",
        ]
        if spec["source"] != "internal-file":
            lines += [
                "write(probe_u) 777" if fmt is None else "write(probe_u,'(A)') 'NEXT'",
                "rewind(probe_u)",
            ]
        else:
            # Retain internal spaces and all units without newline translation.
            lines += [
                f"open(newunit=probe_u,file=trim(directory)//'{filename}',status='replace', &",
                "access='stream',form='unformatted')",
                "write(probe_u) probe_buffer",
                "close(probe_u)",
            ]
        lines += [
            f"read({control},iostat=probe_ios,iomsg=probe_message){suffix}",
            f"call condition('{row['id']}.condition',probe_ios)",
            f"write(*,'(A,1X,I0)') '{row['id']}.iostat',probe_ios",
            "if(probe_ios==0) then",
            "probe_index=0",
        ]

        def output(nodes):
            for node in nodes:
                if "repeat" in node:
                    lines.append(
                        f"do {node['index']}={node['start']},{node['stop']},{node['step']}"
                    )
                    output(node["body"])
                    lines.append("end do")
                else:
                    expression = node["expression"]
                    lines.append("probe_index=probe_index+1")
                    prefix = f"'{row['id']}.value_',probe_index,' '"
                    if node["type"] == "real":
                        width = node["kind"] * 2
                        value = f"transfer({expression},0_int{node['kind'] * 8})"
                        lines.append(
                            f"write(*,'(A,I0,A,Z{width}.{width})') {prefix},{value}"
                        )
                    elif node["type"] == "character":
                        lines.append(
                            f"write(*,'(A,I0,A)',advance='no') {prefix}//'hex:'"
                        )
                        lines.append(f"do probe_j=1,len({expression})")
                        lines.append(
                            f"write(*,'(Z2.2)',advance='no') iachar({expression}(probe_j:probe_j))"
                        )
                        lines.extend(["end do", "write(*,*)"])
                    else:
                        edit = "L1" if node["type"] == "logical" else "I0"
                        lines.append(
                            f"write(*,'(A,I0,A,{edit})') {prefix},{expression}"
                        )

        output(spec["plan"])
        if spec["source"] == "internal-file":
            lines += [f"read({control},iostat=probe_ios){suffix}"]
        elif fmt is None:
            lines += ["read(probe_u,iostat=probe_ios) probe_next"]
        else:
            lines += ["read(probe_u,'(A4)',iostat=probe_ios) probe_text"]
        lines += [f"call condition('{row['id']}.next_condition',probe_ios)"]
        if spec["source"] != "internal-file":
            if fmt is None:
                lines += [
                    f"if(probe_ios==0) write(*,'(A,1X,I0)') '{row['id']}.next_value',probe_next"
                ]
            else:
                lines += [
                    f"if(probe_ios==0) write(*,'(A,1X,A,4Z2.2)') '{row['id']}.next_value','hex:', &",
                    "(iachar(probe_text(probe_j:probe_j)),probe_j=1,4)",
                ]
            lines += ["close(probe_u)"]
        lines += ["end if", f"end subroutine witness_{case_index}"]
    lines += [
        "subroutine condition(label,ios)",
        "character(*) :: label",
        "integer :: ios",
        "if(ios==0) then",
        "write(*,'(A,1X,A)') label,'OK'",
        "else if(is_iostat_end(ios)) then",
        "write(*,'(A,1X,A)') label,'EOF'",
        "else",
        "write(*,'(A,1X,A)') label,'ERROR'",
        "end if",
        "end subroutine",
        "end program",
    ]
    wrapped = []
    for line in "\n".join(lines).splitlines():
        while len(line) > 120:
            quoted = False
            cuts = []
            for index, char in enumerate(line[:110]):
                if char == "'":
                    quoted = not quoted
                if not quoted and char in (",", " "):
                    cuts.append(index + 1)
            if not cuts:
                raise ValueError("generated native line cannot be wrapped")
            cut = cuts[-1]
            wrapped.append(line[:cut] + " &")
            line = "  & " + line[cut:].lstrip()
        wrapped.append(line)
    return "\n".join(wrapped) + "\n"
