"""Version 2 structured recipes for mixed binary and dependent complex input."""
from copy import deepcopy
import struct

from tests.generated.cases import Draws, MODES, SOURCES

GENERATOR_VERSION = 2
KINDS = (1, 2, 4, 8, 16)
FRAMINGS = (0, 8, 3)
BINARY_OPERATIONS = ("integer_kinds", "logical_kinds", "mixed", "singles", "doubles", "characters")
BITS = {4: ("00000000", "80000000", "3DCCCCCD", "00000001", "7F800000", "7FC12345"),
        8: ("0000000000000000", "8000000000000000", "3FB999999999999A",
            "0000000000000001", "7FF0000000000000", "7FF8123456789ABC")}


def frame(payload, maximum=0):
    """Encode complete GNU logical records, including zero-length payloads."""
    parts = [payload] if not maximum or not payload else [payload[i:i+maximum] for i in range(0,len(payload),maximum)]
    return b"".join(struct.pack("<i",-len(part) if i+1<len(parts) else len(part))+part+
                    struct.pack("<i",-len(part) if i else len(part)) for i,part in enumerate(parts))


def _bytes(field):
    if "bits" in field:
        return bytes.fromhex(field["bits"])[::-1]
    if field["family"] == "character":
        return bytes.fromhex(field["hex"])
    return int(field["value"]).to_bytes(field["kind"],"little",signed=field["family"] == "integer")


def _fields(operation, draws):
    if operation == "integer_kinds":
        return [dict(family="integer",kind=k,value=draws.choose((-(1 << (8*k-1)),(1 << (8*k-1))-1,-7,0,17))) for k in KINDS]
    if operation == "logical_kinds":
        return [dict(family="logical",kind=k,value=draws.choose((0,1))) for k in KINDS]
    if operation == "mixed":
        return [dict(family="integer",kind=4,value=draws.choose((-17,0,2147483647))),
                dict(family="real",kind=4,bits=draws.choose(BITS[4])),
                dict(family="real",kind=8,bits=draws.choose(BITS[8])),
                dict(family="logical",kind=1,value=draws.choose((0,1))),
                dict(family="logical",kind=4,value=draws.choose((0,1))),
                dict(family="character",hex="412000FF0D0A")]
    if operation == "characters":
        width = draws.choose((1,3,6,17))
        return [dict(family="character",hex=bytes(draws.choose((0,10,13,32,65,255)) for _ in range(width)).hex()) for _ in range(2)]
    kind = 4 if operation == "singles" else 8
    return [dict(family="real",kind=kind,bits=draws.choose(BITS[kind])) for _ in range(3)]


def render(recipe):
    """Render structured values; dependent extents always remain bounded."""
    case = deepcopy(recipe)
    spec = case["structure"]
    scenario = "eof" if case["scenario"] == "recover-eof" else case["scenario"]
    if case["generator_engine"] == "binary":
        fields = spec["fields"]
        payload = b"".join(map(_bytes,fields))
        operation = spec["operation"]
        count = len(fields) if operation in ("singles","doubles","characters") else 1
        length = len(bytes.fromhex(fields[0]["hex"])) if operation == "characters" else 0
        raw = frame(payload,case["framing"])+frame(struct.pack("<i",17))
        first = dict(label="first",operation=operation,count=count,length=length)
        if scenario == "partial":
            first.update(operation="characters",count=1,length=min(1,len(payload)))
        elif scenario == "oversized":
            first.update(operation="characters",count=1,length=len(payload)+1)
        elif scenario == "short-payload":
            raw = frame(payload[:-1],case["framing"])+frame(struct.pack("<i",17))
        elif scenario == "eof":
            raw = b""
        steps = [first]
        if scenario in ("oversized","short-payload","eof"):
            steps.append(dict(label="recover",operation="rewind",count=0,length=0))
            # A byte prefix is always safe even if the original typed record is short.
            steps.append(dict(label="prefix",operation="characters",count=1,length=0))
        else:
            steps += [dict(label="next",operation="integers",count=1,length=0),
                      dict(label="eof",operation="integers",count=1,length=0),
                      dict(label="recover",operation="rewind",count=0,length=0),
                      dict(label="again",operation=operation,count=count,length=length)]
        case.update(raw_hex=raw.hex(),steps=steps,file="expanded")
        return case

    pairs = spec["pairs"]
    if not 0 <= len(pairs) <= 4:
        raise ValueError("dependent complex count must be 0..4")
    n = len(pairs)
    if case["layout"] == "dependent":case["count"] = n
    kind = case["kind"]
    if case["engine"] == "binary":
        pair_bytes = [b"".join(bytes.fromhex(component)[::-1] for component in pair) for pair in pairs]
        if case["layout"] == "dependent":
            payload = struct.pack("<i",n)+b"".join(pair_bytes)
        else:
            payload = struct.pack("<i",17)+pair_bytes[0]+struct.pack("<d",1.25)+b"ABCDEF"+pair_bytes[1]
        if scenario in ("short-imaginary","recover-error"):
            payload = payload[:-1]
        raw = b"" if scenario == "eof" else frame(payload,case["framing"])+frame(struct.pack("<i",17))
        case.update(raw_hex=raw.hex(),data="",records=None,binary="expanded",mutation="normal")
        return case

    separator = "," if case["decimal"] == "POINT" else ";"
    def component(text):
        return text.replace(".",",") if case["decimal"] == "COMMA" else text
    pairs = [[component(text) for text in pair] for pair in pairs]
    if scenario in ("bad-imaginary","recover-error"):
        pairs[-1][1] = "bad"
    if case["engine"] == "list":
        tokens = [f"({real}{separator}{imag})" for real,imag in pairs]
        if case["layout"] == "dependent":
            prefix = "" if scenario == "null-count" else str(n)
            if scenario == "slash":
                tokens = ["/"]
            elif scenario == "partial-slash":
                tokens = [tokens[0],"/"]
            elif scenario == "eof":
                tokens = tokens[:1]
            body = f"{n} /" if scenario == "slash" else (separator+" ").join([prefix,*tokens])
        else:
            body = (separator+" ").join(["17",tokens[0],component("1.25"),"'ABCDEF'",tokens[1]])
        records = [body]
        if case["source"] == "array" and scenario not in ("eof","slash"):
            # Split only at an inter-destination separator, preserving the token grammar.
            split = body.find(separator+" ") + len(separator+" ")
            records = [body[:split],body[split:]]
    else:
        width = 64
        fields = [text.rjust(width) for pair in pairs for text in pair]
        prefix = str(n).rjust(4) if case["layout"] == "dependent" else "  17"
        code = {"UP":"RU","DOWN":"RD","ZERO":"RZ","NEAREST":"RN","COMPATIBLE":"RC","PROCESSOR_DEFINED":"RP"}[case["rounding"]]
        edit = spec["edit"]
        pair_edit = f"{code},{edit}{width}.3,RN,{edit}{width}.3"
        if case["layout"] == "dependent":
            case["format"] = f"(I4,4({pair_edit}),:)"
            if scenario == "eof":
                fields = fields[:2]
                case["format"] = f"(I4,({pair_edit}))"
            elif scenario == "reversion":
                case["format"] = f"(I4,/({pair_edit}))"
        else:
            case["format"] = f"(I4,{pair_edit},F{width}.3,A6,{pair_edit},:)"
            fields = [*fields[:2],component("1.25").rjust(width),"ABCDEF",*fields[2:]]
        records = [prefix+"".join(fields)]
        if scenario == "reversion":
            records = [prefix,*["".join(fields[i:i+2]) for i in range(0,len(fields),2)]]
    if case["source"] == "array":
        width = max(map(len,records),default=0)
        case["records"] = [record.ljust(width) for record in records]
        case["data"] = "".join(case["records"])
    elif case["source"] == "scalar":
        case.update(records=None,data=records[0])
    else:
        ending = spec["ending"]
        case.update(records=None,data=ending.join(records)+ending)
        if scenario != "eof":
            case["data"] += "NEXT  "+ending
    return case


def generate(seed):
    """A fixed coverage matrix with seeded values and modes, not random case selection."""
    cases = []
    def add(family,scenario,**settings):
        index = len(cases)
        draws = Draws(f"expanded-v2:{seed}",index)
        case = dict(id=f"v2-s{seed}-{index:04d}-{family}",seed=seed,index=index,generator_version=2,
                    generator_engine=family,scenario=scenario,**settings)
        if family == "binary":
            case["structure"] = dict(operation=case.pop("operation"),fields=_fields(settings["operation"],draws))
        else:
            binary = settings["engine"] == "binary"
            count = 0 if scenario == "zero" else 2 if settings["layout"] == "mixed" or scenario == "null-count" else draws.choose((2,3,4))
            pair = lambda:[draws.choose(BITS[case["kind"]]) for _ in range(2)] if binary else [draws.choose(("0.1","-0","1.25","1D2","NaN")) for _ in range(2)]
            case.update(count=count,decimal=draws.choose(("POINT","COMMA")),blank=draws.choose(("NULL","ZERO")),
                        pad=draws.choose(("YES","NO")),rounding=MODES[index % len(MODES)],
                        format="*",post="rewind" if scenario in ("recover-error","recover-eof") else
                            "backspace" if scenario == "backspace" else "none",
                        scope="supported",binary=None,mutation="normal",
                        structure=dict(pairs=[pair() for _ in range(count)],edit=draws.choose(("F","E","D","ES","EN","G")),
                                       ending=draws.choose(("\n","\r\n"))))
            if settings["source"] != "external":
                case["post"] = "none"
        cases.append(render(case))
    for operation in BINARY_OPERATIONS:
        for framing in FRAMINGS:
            for scenario in ("success","partial","oversized","short-payload","eof"):
                add("binary",scenario,operation=operation,framing=framing)
    for engine in ("list","formatted"):
        for kind in (4,8):
            for source in SOURCES:
                for layout in ("dependent","mixed"):
                    scenarios = ["success","bad-imaginary"]
                    if layout == "dependent":
                        scenarios += ["zero","eof"]
                        if engine == "list":
                            scenarios += ["null-count","slash","partial-slash"]
                        elif source != "scalar":
                            scenarios += ["reversion"]
                    if source == "external":
                        scenarios += ["recover-error","backspace"]
                        if layout == "dependent":scenarios += ["recover-eof"]
                    for scenario in scenarios:
                        add("complex",scenario,engine=engine,kind=kind,source=source,layout=layout)
    for kind in (4,8):
        for layout in ("dependent","mixed"):
            for framing in FRAMINGS:
                scenarios = ["success","short-imaginary","eof","backspace","recover-error","recover-eof"]
                if layout == "dependent":scenarios += ["zero"]
                for scenario in scenarios:
                    add("complex",scenario,engine="binary",kind=kind,source="external",layout=layout,framing=framing)
    return cases


def coverage(cases):
    """Explicit populated matrix cells for review and assertions."""
    cells = {tuple(str(case.get(key,"-")) for key in ("generator_engine","engine","layout","source","kind","framing","scenario"))
             +(case["structure"].get("operation","-"),) for case in cases}
    return [list(cell) for cell in sorted(cells)]
