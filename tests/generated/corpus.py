"""Complete composed input recipes for pinned, redistributable LAPACK decks."""
from io import BytesIO, TextIOWrapper
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIRECTORY = ROOT / "tests/fixtures/corpus/lapack"
PROGRAM = ROOT / "tests/generated/programs/corpus.f90"


def recipes():
    result = []
    for filename in ("dtest.in", "ztest.in", "zgg.in"):
        steps = []
        def add(label, family="integers", count=1, width=0):
            steps.append(dict(label=label, family=family, count=count, width=width))
        if filename == "zgg.in":
            add("title", "characters", width=80)
            add("n_count");add("n", count="n_count")
            add("parameter_count")
            for label in ("nb", "nbmin", "nshift", "maxb", "iacc22", "nbcol"):
                add(label, count="parameter_count")
        else:
            add("title", "skip", count=0)
            for label in ("m", "n", "nrhs", "nb"):
                add(label+"_count");add(label, count=label+"_count")
            add("nx", count="nb_count")
            add("rank_count");add("rank", count="rank_count")
        add("threshold", "reals")
        for label in ("test_routines", "test_drivers", "test_errors"):
            add(label, "logicals")
        if filename == "zgg.in":
            add("seed_code")
        add("tail", "tail", width=80 if filename == "zgg.in" else 72)
        result.append(dict(id=filename, steps=steps))
    return result


def controls(recipe):
    indices = {step["label"]: index for index, step in enumerate(recipe["steps"], 1)}
    return "".join(f"{step['label']} {step['family']} "
                   f"{-indices[step['count']] if isinstance(step['count'], str) else step['count']} "
                   f"{step['width']}\n" for step in recipe["steps"])


def python_observation(recipe, profile, *, transport="binary"):
    from fortranread import Character, FortranReader, Integer, Logical, Real, TextStreamPolicy
    from tests.reference.extended_formats_cases import ForwardBytes
    raw = (DIRECTORY / recipe["id"]).read_bytes()
    stream = (ForwardBytes(raw) if transport == "forward" else
              TextIOWrapper(BytesIO(raw), encoding="latin-1", newline="") if transport == "text" else BytesIO(raw))
    kwargs = dict(profile=profile)
    if transport == "text":
        kwargs["text_policy"] = TextStreamPolicy()
    observed, counts = {}, {}
    with FortranReader.from_stream(stream, **kwargs) as reader:
        for step in recipe["steps"]:
            family, label = step["family"], step["label"]
            count = counts[step["count"]] if isinstance(step["count"], str) else step["count"]
            descriptor = (Character(step["width"]) if family in ("characters", "tail") else
                          Real(8) if family == "reals" else Logical() if family == "logicals" else Integer())
            index = 0
            while True:
                index += 1
                name = f"{label}_{index}" if family == "tail" else label
                result = reader.read_result(*((descriptor,) * count),
                    format=f"(A{step['width']})" if family in ("characters", "tail") else "*")
                observed[name+".condition"] = result.condition.value
                if result.condition.value != "OK":
                    return observed
                for j, item in enumerate(result.destinations, 1):
                    value = ("hex:"+item.value.encode("ascii").hex().upper() if item.type.family == "character" else
                             item.real.bits if item.real else str(int(item.value)))
                    observed[f"{name}.value_{j}"] = value
                if family == "integers" and count == 1:
                    counts[label] = result.values[0]
                if family != "tail":
                    break
    return observed
