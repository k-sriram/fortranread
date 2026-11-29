"""Independent native execution. Importing this module never imports the reader."""
from pathlib import Path

from tests.reference import binary_cases, complex_cases, extended_formats_cases, list_cases
from tests.reference.runner import CompilerRunner, parse_protocol, run_command, sha256

MODULES = {"list": list_cases, "formatted": extended_formats_cases, "complex": complex_cases,
           "binary": binary_cases}


def instrument(source):
    """Prove internal-array preparation without changing the READ statements.

    Keep the historical probes frozen. Read each array substring directly from
    the stream and serialize it again before any tested READ can change state.
    """
    text = source.read_text(encoding="utf-8")
    old = """      do j=1,nrecords
        records(j)(:rectlen) = raw((j-1)*rectlen+1:j*rectlen)
      end do"""
    new = """      open(newunit=rawunit, file=trim(path), status='old', action='read', &
        access='stream', form='unformatted')
      if (bytes > 0) read(rawunit) (records(j)(:rectlen),j=1,nrecords)
      close(rawunit)
      open(newunit=rawunit, file='prepared-records.bin', status='replace', &
        access='stream', form='unformatted')
      write(rawunit) (records(j)(:rectlen),j=1,nrecords)
      close(rawunit)"""
    if text.count(old) != 1:
        raise ValueError("Native template preparation changed; review instrumentation")
    return text.replace(old, new)


class NativeOracle:
    """Compile once, then capture bounded recipes with their full subprocess log."""
    def __init__(self, compiler, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.runner = CompilerRunner(compiler)
        self.executables = {}
        self.sources = {}
        for engine, module in MODULES.items():
            source = module.PROGRAM
            template_hash = sha256(source)
            if engine in ("list", "formatted"):
                derived = self.directory / (engine + "-instrumented.f90")
                derived.write_text(instrument(source), encoding="utf-8", newline="\n")
                source = derived
            self.sources[engine] = dict(template_sha256=template_hash, compiled_sha256=sha256(source))
            self.executables[engine] = self.runner.compile(
                source, self.directory, name=engine, extra_flags=("-fcheck=bounds",))

    def observe(self, case):
        engine = case["generator_engine"]
        module = MODULES[engine]
        raw = bytes.fromhex(case["raw_hex"]) if engine == "binary" else case["data"].encode("latin-1")
        path = self.directory / "input.dat"
        path.write_bytes(raw)
        prepared = self.directory / "prepared-records.bin"
        prepared.unlink(missing_ok=True)
        if engine == "binary":
            control = self.directory / "control.txt"
            control.write_text(module.controls(case), encoding="ascii", newline="\n")
            arguments = ("read", str(path), str(control))
        else:
            arguments = module.arguments(case, path)
        record = run_command([str(self.executables[engine]), *arguments], cwd=self.directory,
                             timeout=5, env=self.runner._environment())
        record["operation"] = "execute"
        record["case_id"] = case["id"]
        self.runner.records.append(record)
        observed = parse_protocol(record["stdout"])
        if case.get("source") == "array":
            if not prepared.is_file() or prepared.read_bytes() != raw:
                raise ValueError(f"Native array preparation failed: {case['id']}")
            observed["array_preparation_sha256"] = sha256(prepared)
        return observed
