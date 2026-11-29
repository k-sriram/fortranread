"""Native version 2 transport adapter; the original probes remain unchanged."""
from tests.generated.oracle import NativeOracle as OriginalOracle


class NativeOracle(OriginalOracle):
    def observe(self,case):
        if case.get("engine") == "binary" and case["generator_engine"] == "complex":
            case = dict(case,data=bytes.fromhex(case["raw_hex"]).decode("latin-1"))
        return super().observe(case)
