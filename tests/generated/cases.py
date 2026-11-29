"""Versioned, platform-independent generation of bounded read recipes."""
from copy import deepcopy
import hashlib
import json
import struct

GENERATOR_VERSION = 1
DEFAULT_SEEDS = (20261129, 8675309)
SOURCES = ("external", "scalar", "array")
MODES = ("PROCESSOR_DEFINED", "NEAREST", "COMPATIBLE", "UP", "DOWN", "ZERO")


class Draws:
    """Hash-counter draws keep seeds stable across Python random implementations."""
    def __init__(self, seed, index):
        self.prefix = f"{GENERATOR_VERSION}:{seed}:{index}:"
        self.counter = 0

    def choose(self, items):
        digest = hashlib.sha256((self.prefix + str(self.counter)).encode("ascii")).digest()
        self.counter += 1
        return items[int.from_bytes(digest[:8], "big") % len(items)]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _source(case, records, draws):
    if case["source"] == "array":
        width = max(map(len, records), default=0)
        case["records"] = [record.ljust(width) for record in records]
        case["data"] = "".join(case["records"])
    elif case["source"] == "scalar":
        case["data"] = records[0] if records else ""
        case["records"] = None
    else:
        ending = draws.choose(("\n", "\r\n", "\r"))
        case["data"] = ending.join([*records, "NEXT  "]) + draws.choose((ending, ""))
        case["records"] = None
    return case


def generate(seed, count=256):
    if type(seed) is not int or type(count) is not int or not 1 <= count <= 100000:
        raise ValueError("seed must be an integer and count must be 1..100000")
    result = []
    for index in range(count):
        draws = Draws(seed, index)
        engine = ("list", "formatted", "complex", "binary")[index % 4]
        serial = index // 4
        source = SOURCES[serial % 3]
        decimal = draws.choose(("POINT", "COMMA"))
        case = dict(id=f"s{seed}-{index:05d}-{engine}", engine=engine, source=source,
                    count=draws.choose((0, 1, 2, 3, 4)), decimal=decimal,
                    blank=draws.choose(("NULL", "ZERO")), pad=draws.choose(("YES", "NO")),
                    rounding=draws.choose(MODES), post=draws.choose(("none", "none", "rewind")),
                    format="*", records=None, generator_version=GENERATOR_VERSION,
                    seed=seed, index=index)
        malformed = draws.choose((False, False, True))
        case["intent"] = "malformed-value-or-short-input" if malformed else "valid-token-grammar"
        # Internal files are reread from the beginning by each statement. The
        # list-directed template supports REWIND, but not BACKSPACE.
        if source != "external" or engine == "list" and case["post"] == "backspace":
            case["post"] = "none"
        sep = "," if decimal == "POINT" else ";"
        real = draws.choose(("0", "-0", "0.1", "-1.25", "1D2", "1-02", "Inf", "NaN",
                             "1.000000059604644775390625", "1E-1000"))
        if decimal == "COMMA":
            real = real.replace(".", ",")
        if engine == "list":
            operation = ("integers", "singles", "doubles", "logicals", "characters",
                         "i_r", "r_i", "charsizes", "dependent", "nested")[(serial // 3) % 10]
            case["operation"] = operation
            if operation == "nested":
                tokens = ["2", "2", "11", "12", "1", "13"]
            elif operation == "dependent":
                n = draws.choose((0, 1, 2, 4))
                tokens = [str(n), *[str(draws.choose((-7, 0, 11, 42))) for _ in range(n)]]
            elif operation == "i_r":
                tokens = ["17", real]
            elif operation == "r_i":
                tokens = [real, "17"]
            elif operation == "charsizes":
                tokens = ["'A B'", "'C''D'", "'Q'"]
            else:
                token = ("'A B'" if operation == "characters" else
                         draws.choose(("T", ".FALSE.", "true")) if operation == "logicals" else
                         real if operation in ("singles", "doubles") else str(draws.choose((-99, 0, 7, 2147483647))))
                tokens = [token] * case["count"]
                if case["count"] and draws.choose((False, True)):
                    tokens = [str(case["count"]) + "*" + token]
            if malformed:
                tokens.append(draws.choose(("bad", "'unterminated", ")", "0*")))
                if tokens:
                    tokens[-2:-1] = []
            elif operation not in ("dependent", "nested") and tokens and draws.choose((False, True)):
                tokens[-1] = draws.choose(("", "/", tokens[-1]))
            body = (sep + " ").join(tokens)
            records = [body] if source != "array" or len(tokens) < 2 else [
                (sep + " ").join(tokens[:len(tokens)//2]), (sep + " ").join(tokens[len(tokens)//2:])]
        elif engine == "formatted":
            operations = tuple(f"{family}_{kind}" for family in ("integer", "logical") for kind in (1, 2, 4, 8, 16)) + ("singles", "doubles", "characters", "all_types")
            operation = operations[(serial // 3) % len(operations)]
            case["operation"] = operation
            width = draws.choose((4, 8, 16, 40))
            if operation.startswith("integer_"):
                bits = 8 * int(operation.split("_")[1])
                token = str(draws.choose((-(1 << (bits-1)), (1 << (bits-1))-1, -7, 0, 17)))
                letter = draws.choose(('I', 'G'))
                edit = f"{letter}{width}" + (".0" if letter == "G" else "")
            elif operation.startswith("logical_"):
                token = draws.choose(("T", ".FALSE.", " F", "T trailing"))
                letter = draws.choose(('L', 'G'))
                edit = f"{letter}{width}" + (".0" if letter == "G" else "")
            elif operation == "characters":
                token = draws.choose(("ABCDEF", "A\tB", "12 34", ""))
                letter = draws.choose(('A', 'G'))
                edit = f"{letter}{width}" + (".0" if letter == "G" else "")
            elif operation == "all_types":
                token="";edit="I4,F8.2,L4,A6"
            else:
                token=real;edit=f"{draws.choose(('F','E','D','ES','EN','G'))}{width}.{draws.choose((0,2,5))}"
            if operation == "all_types":
                records=["0017"+"    1.25"+"T   "+"ABCDEF"]
            else:
                if malformed:token=draws.choose(("bad", "--7", "", "(1,2)"))
                prefix=draws.choose(("", "1X,", "T2,", "T2,TL1,"))
                fields=[token.ljust(width) for _ in range(case["count"])]
                records=[(" " if prefix in ("1X,", "T2,") else "")+"".join(fields)]
                edit=prefix+f"{draws.choose((1,2,4))}({edit})"
            controls=draws.choose(("RN", "RU", "RD", "RZ", "RC", "RP"))+","+draws.choose(("BN","BZ"))+","+("DP" if decimal=="POINT" else "DC")
            scale=draws.choose((-2,0,3))
            case["format"]=f"({controls},{scale}P,{edit},:)"
            if source=="array" and len(records[0])>width*2:records=[records[0][:width*2],records[0][width*2:]]
        elif engine == "complex":
            case.update(kind=draws.choose((4,8)),layout="array",scope="supported",binary=None,mutation="normal")
            case["engine"]="list" if draws.choose((True,False)) else "formatted"
            case["generator_engine"]="complex"
            if case["engine"]=="list":
                token=f"({real}{sep}{real})"
                if malformed:token=draws.choose(("(1,)","(,2)","(bad,2)","(1,2", "1,2"))
                body=(sep+" ").join([token]*case["count"])
                if case["count"] and not malformed and draws.choose((False,True)):body=str(case["count"])+"*"+token
            else:
                width=draws.choose((8,16,40));edit=draws.choose(("F","E","D","ES","EN","G"))
                case["format"]=f"({draws.choose(('RN','RU','RD','RZ','RC'))},{2*draws.choose((1,2))}{edit}{width}.3,:)"
                token="bad" if malformed else real
                body="".join(token.ljust(width) for _ in range(2*case["count"]))
            records=[body]
            if source=="array" and len(body)>32:records=[body[:32],body[32:]]
        else:
            values=[draws.choose((-100,0,1,17,2147483647)) for _ in range(draws.choose((0,1,2,4)))]
            payload=struct.pack('<'+'i'*len(values),*values)
            marker=struct.pack('<i',len(payload));raw=marker+payload+marker
            raw+=struct.pack('<iii',4,17,4)
            if malformed:raw=raw[:draws.choose(tuple(range(len(raw)+1)))]
            case=dict(id=case['id'],generator_engine='binary',raw_hex=raw.hex(),file='generated',
                      steps=[dict(label='first',operation='integers',count=case['count'],length=0),
                             dict(label='reset',operation='rewind',count=0,length=0),
                             dict(label='again',operation='integers',count=len(values),length=0)],
                      seed=seed,index=index,generator_version=GENERATOR_VERSION,intent=case['intent'])
            result.append(case);continue
        if case.get('operation') in ('dependent','nested') and malformed:
            # Retain a bounded prefix for implied-DO counts in the native probe.
            records=['2 1 bad' if case['operation']=='dependent' else '2 1 17 1 bad']
        case.setdefault('generator_engine',engine)
        result.append(_source(case,records,draws))
    return result


def with_data(case, data):
    """Keep a reduced input recipe internally consistent with its source form."""
    candidate=deepcopy(case)
    if 'raw_hex' in candidate:
        candidate['raw_hex']=data.hex() if isinstance(data,bytes) else data.encode('latin-1').hex()
    elif candidate['source']=='array':
        candidate['records']=[data];candidate['data']=data
    else:candidate['data']=data
    return candidate
