"""Choose a measured processor explicitly, independently of the Python host."""

from fortranread import Complex, FortranReader, ProcessorProfile, Real

windows = ProcessorProfile.load()
linux = ProcessorProfile.load("gfortran-15.1.0-x86_64-linux-gnu")
assert windows.policy_id == "gnu-15.1.0-mingw32-v1"
assert linux.policy_id == "gnu-15.1.0-linux-gnu-v1"


def input_bits(profile: ProcessorProfile) -> str:
    with FortranReader.internal("0.1", profile=profile) as reader:
        result = reader.read_result(Real(), rounding="DOWN")
        assert result.destinations[0].real is not None
        return result.destinations[0].real.bits


assert input_bits(windows) == "3DCCCCCD"
assert input_bits(linux) == "3DCCCCCC"
with FortranReader.internal("(0.1,-0.1)", profile=linux) as reader:
    result = reader.read_result(Complex(), rounding="UP")
    metadata = result.destinations[0].complex
    assert metadata is not None
    assert metadata.real.bits == "3DCCCCCD"
    assert metadata.imag.bits == "BDCCCCCC"
print(
    "Explicit processor profiles preserve their own rounding on the current Python host."
)
