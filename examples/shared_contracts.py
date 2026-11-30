"""Exercise shared contracts with already converted values; no input parsing."""

from fortranread import (
    UNCHANGED,
    UNDEFINED,
    AssignmentState,
    Field,
    Integer,
    IOCondition,
    ProcessorProfile,
    ReadPlan,
    Real,
    Repeat,
)


def main() -> None:
    profile = ProcessorProfile.load()
    assert profile.supported_operations == frozenset(
        {"list-directed", "explicit-formatted", "sequential-unformatted"}
    )
    plan = ReadPlan(
        Field("count", Integer(), initial=2),
        Repeat("samples", Real(kind=8), count=lambda values: values["count"]),
    )
    execution = plan.start(profile)
    assert execution.next_destination().path == ("count",)
    execution.retain()
    for index, value in enumerate((1.5, 2.5)):
        assert execution.next_destination().path == ("samples", index)
        execution.assign(value)
    assert execution.next_destination() is None
    result = execution.finish()
    assert result.values == (2, (1.5, 2.5))
    assert result.destinations[0].assignment is AssignmentState.UNCHANGED
    print("completed:", result.values)

    # Ending before expansion must not call a later dependency.
    stopped = plan.start(profile)
    assert stopped.next_destination().path == ("count",)
    stopped.assign(2)
    retained = stopped.finish(terminated=True)
    assert retained.values == (2, UNCHANGED)
    assert len(retained.destinations) == 1
    print("terminated:", retained.values)

    failed = plan.start(profile)
    failed.next_destination()
    failed.assign(2)
    outcome = failed.finish(IOCondition.EOF)
    assert outcome.values == (UNDEFINED, UNDEFINED)
    assert len(outcome.destinations) == 1
    print("endfile:", outcome.values)


if __name__ == "__main__":
    main()
