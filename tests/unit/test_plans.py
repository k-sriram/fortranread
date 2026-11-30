from dataclasses import FrozenInstanceError

import pytest

from fortranread import (
    UNCHANGED,
    UNDEFINED,
    AssignmentState,
    Character,
    Field,
    FilePosition,
    Integer,
    IOCondition,
    Logical,
    PositionKnowledge,
    ReadContext,
    ReaderStateError,
    ReadPlan,
    ReadPlanError,
    Real,
    Repeat,
    UnsupportedFeatureError,
)


def transfer(plan, profile, values):
    execution = plan.start(profile)
    paths = []
    for value in values:
        pending = execution.next_destination()
        assert pending is not None
        paths.append(pending.path)
        if value is UNCHANGED:
            execution.retain()
        else:
            execution.assign(value)
    assert execution.next_destination() is None
    return execution.finish(), paths


def test_simple_plan_and_initial_states(profile):
    plan = ReadPlan.from_types(
        Integer(),
        Integer(),
        Logical(),
        Character(2),
        initial=(8, UNDEFINED, False, "  "),
    )
    result, paths = transfer(plan, profile, (8, UNCHANGED, UNCHANGED, "AB"))
    assert result.values == (8, UNDEFINED, False, "AB")
    assert paths == [("_0",), ("_1",), ("_2",), ("_3",)]
    assert [item.assignment for item in result.destinations] == [
        AssignmentState.ASSIGNED,
        AssignmentState.UNCHANGED,
        AssignmentState.UNCHANGED,
        AssignmentState.ASSIGNED,
    ]
    unspecified, _ = transfer(
        ReadPlan.from_types(Integer(), Real()), profile, (UNCHANGED, UNCHANGED)
    )
    assert unspecified.values == (UNCHANGED, UNCHANGED)
    empty, paths = transfer(ReadPlan(), profile, ())
    assert empty.values == () and paths == []


@pytest.mark.parametrize(
    "build,error",
    [
        (lambda: ReadPlan(Integer()), TypeError),
        (lambda: Field("x", int), TypeError),
        (lambda: Field("", Integer()), ValueError),
        (lambda: ReadPlan(Field("x", Integer()), Field("x", Real())), ValueError),
        (lambda: Repeat("x", Integer(), True), TypeError),
        (lambda: Repeat("x", Integer(), -1), ValueError),
        (lambda: Repeat("x", Integer(), 2, initial=[1]), ValueError),
        (lambda: ReadPlan.from_types(Integer(), initial=()), ValueError),
        (lambda: ReadPlan.from_types(Character(2), initial="ab"), TypeError),
        (lambda: Field("x", Integer(), None), TypeError),
    ],
)
def test_invalid_static_structure(build, error):
    with pytest.raises(error):
        build()


def test_static_validation_precedes_callbacks_and_transfer(profile):
    calls = []
    plan = ReadPlan(
        Repeat("first", Integer(), lambda values: calls.append("called") or 0),
        Field("later", Real(10)),
    )
    with pytest.raises(UnsupportedFeatureError):
        plan.start(profile)
    assert calls == []
    with pytest.raises(ValueError):
        ReadPlan(Field("x", Character(3), "a")).validate(profile)
    with pytest.raises(ValueError):
        ReadPlan(Field("x", Real(), 0.1)).start(profile)
    with pytest.raises(TypeError):
        ReadPlan(Repeat("x", Logical(), 0, initial=(False, 1))).validate(profile)
    with pytest.raises(ValueError):
        ReadPlan(
            Repeat("x", ReadPlan(Field("a", Integer())), 1, initial=((1, 2),))
        ).validate(profile)


def test_fixed_zero_and_nested_groups(profile):
    plan = ReadPlan(
        Repeat("zero", Integer(), 0),
        Repeat(
            "rows",
            ReadPlan(
                Field("id", Integer()),
                Repeat("samples", Real(8), 2),
            ),
            2,
        ),
    )
    result, paths = transfer(plan, profile, (1, 1.5, 2.5, 2, 3.5, 4.5))
    assert result.values == ((), ((1, (1.5, 2.5)), (2, (3.5, 4.5))))
    assert paths == [
        ("rows", 0, "id"),
        ("rows", 0, "samples", 0),
        ("rows", 0, "samples", 1),
        ("rows", 1, "id"),
        ("rows", 1, "samples", 0),
        ("rows", 1, "samples", 1),
    ]


def test_dependent_expansion_is_lazy_once_and_in_transfer_order(profile):
    contexts = []

    def count(values):
        contexts.append(values)
        assert list(values) == ["n"]
        assert "later" not in values
        with pytest.raises(TypeError):
            values["n"] = 99
        return values["n"]

    plan = ReadPlan(
        Field("n", Integer()), Repeat("x", Real(8), count), Field("later", Integer())
    )
    execution = plan.start(profile)
    assert contexts == []
    execution.next_destination()
    execution.assign(2)
    assert contexts == []
    assert execution.next_destination().path == ("x", 0)
    execution.assign(0.5)
    assert execution.next_destination().path == ("x", 1)
    execution.assign(1.5)
    assert execution.next_destination().path == ("later",)
    execution.assign(9)
    assert execution.next_destination() is None
    assert execution.finish().values == (2, (0.5, 1.5), 9)
    assert len(contexts) == 1 and contexts[0]["n"] == 2


def test_retained_count_is_a_valid_dependency(profile):
    result, _ = transfer(
        ReadPlan(
            Field("n", Integer(), 2),
            Repeat("x", Integer(), lambda v: v["n"], initial=(7, 8, 9)),
        ),
        profile,
        (UNCHANGED, UNCHANGED, UNCHANGED),
    )
    assert result.values == (2, (7, 8))
    zero, _ = transfer(
        ReadPlan(
            Field("n", Integer()), Repeat("x", Integer(), lambda v: max(0, v["n"]))
        ),
        profile,
        (-3,),
    )
    assert zero.values == (-3, ())


@pytest.mark.parametrize("count", [0, 2])
def test_integer_subclasses_use_integer_dispatch_even_when_callable(profile, count):
    class IntegerCount(int):
        def __call__(self, context):
            pytest.fail("an integer count must not be invoked as a callback")

    values = tuple(range(count))
    result, paths = transfer(
        ReadPlan(Repeat("x", Integer(), IntegerCount(count))), profile, values
    )
    assert result.values == (values,)
    assert paths == [("x", index) for index in range(count)]


@pytest.mark.parametrize("prior", [UNCHANGED, UNDEFINED])
def test_undefined_dependencies_abort_with_diagnostic_progress(profile, prior):
    execution = ReadPlan(
        Field("n", Integer(), prior), Repeat("x", Integer(), lambda values: values["n"])
    ).start(profile)
    execution.next_destination()
    execution.retain()
    with pytest.raises(ReadPlanError, match="dependency") as caught:
        execution.next_destination()
    assert caught.value.progress.aborted
    assert caught.value.progress.destinations[0].value is prior
    assert caught.value.progress.extents == ()
    for action in (execution.next_destination, execution.retain, execution.finish):
        with pytest.raises(ReaderStateError):
            action()


@pytest.mark.parametrize(
    "count",
    [
        lambda v: -1,
        lambda v: True,
        lambda v: 2.0,
        lambda v: v["future"],
        lambda v: 1 // 0,
    ],
)
def test_invalid_dependencies_are_plan_errors_not_io_conditions(profile, count):
    execution = ReadPlan(
        Field("prefix", Integer()),
        Repeat("x", Integer(), count),
        Field("future", Integer()),
    ).start(profile)
    execution.next_destination()
    execution.assign(4)
    with pytest.raises(ReadPlanError) as caught:
        execution.next_destination()
    assert caught.value.progress.destinations[0].value == 4
    assert caught.value.__cause__ is not None


def test_nested_scope_uses_earlier_values_and_parent_names(profile):
    plan = ReadPlan(
        Field("outer", Integer()),
        Repeat(
            "rows",
            ReadPlan(
                Field("n", Integer()),
                Repeat("x", Integer(), lambda v: v["outer"] + v["n"]),
            ),
            2,
        ),
    )
    result, _ = transfer(plan, profile, (1, 1, 2, 3, 0, 4))
    assert result.values == (1, ((1, (2, 3)), (0, (4,))))
    shadow = ReadPlan(
        Field("n", Integer()),
        Repeat(
            "rows",
            ReadPlan(
                Repeat("x", Integer(), lambda v: v["n"]),
                Field("n", Integer()),
            ),
            1,
        ),
    ).start(profile)
    shadow.next_destination()
    shadow.assign(2)
    with pytest.raises(ReadPlanError, match="not earlier"):
        shadow.next_destination()


def test_nested_initial_defaults_and_overrides_are_frozen(profile):
    source = [[3, [7, 8]], [4, [9, 10]]]
    plan = ReadPlan(
        Repeat(
            "rows",
            ReadPlan(
                Field("n", Integer(), 1),
                Repeat("x", Integer(), 2, initial=(5, 6)),
            ),
            2,
            initial=source,
        )
    )
    source[0][0] = 999
    result, _ = transfer(plan, profile, (UNCHANGED,) * 6)
    assert result.values == (((3, (7, 8)), (4, (9, 10))),)
    defaults, _ = transfer(
        ReadPlan(
            Repeat(
                "rows",
                ReadPlan(
                    Field("n", Integer(), 1),
                    Repeat("x", Integer(), 2, initial=(5, 6)),
                ),
                1,
            )
        ),
        profile,
        (UNCHANGED,) * 3,
    )
    assert defaults.values == (((1, (5, 6)),),)
    undefined, _ = transfer(
        ReadPlan(
            Repeat("rows", ReadPlan(Field("n", Integer(), 1)), 1, initial=UNDEFINED)
        ),
        profile,
        (UNCHANGED,),
    )
    assert undefined.values == (((UNDEFINED,),),)
    cyclic = []
    cyclic.append(cyclic)
    with pytest.raises(ValueError, match="cycles"):
        Repeat("x", Integer(), 0, initial=cyclic)


def test_dynamic_count_exceeding_initial_capacity_aborts_after_prefix(profile):
    execution = ReadPlan(
        Field("n", Integer()), Repeat("x", Integer(), lambda v: v["n"], initial=(9,))
    ).start(profile)
    execution.next_destination()
    execution.assign(2)
    with pytest.raises(ReadPlanError, match="capacity") as caught:
        execution.next_destination()
    assert caught.value.progress.destinations[0].value == 2


@pytest.mark.parametrize("condition", [IOCondition.EOF, IOCondition.ERROR])
def test_condition_invalidates_transferred_and_remaining_destinations(
    profile, condition
):
    calls = []
    execution = ReadPlan(
        Field("n", Integer(), 1),
        Repeat("known", Integer(), 2, initial=(7, 8)),
        Repeat("unknown", Integer(), lambda v: calls.append("evaluated") or v["n"]),
    ).start(profile)
    execution.next_destination()
    execution.assign(1)
    execution.next_destination()
    execution.assign(99)
    assert execution.next_destination().path == ("known", 1)
    result = execution.finish(condition)
    assert result.values == (UNDEFINED, (UNDEFINED, UNDEFINED), UNDEFINED)
    assert [item.path for item in result.destinations] == [
        ("n",),
        ("known", 0),
        ("known", 1),
    ]
    assert all(
        item.assignment is AssignmentState.INDETERMINATE for item in result.destinations
    )
    assert calls == []
    assert (
        execution.progress.destinations[-1].value == 99
    )  # diagnostic observation only
    if condition is IOCondition.ERROR:
        assert result.position.knowledge is PositionKnowledge.INDETERMINATE


def test_early_termination_preserves_known_shapes_without_evaluating_counts(profile):
    calls = []
    execution = ReadPlan(
        Field("n", Integer(), 2),
        Repeat("x", Integer(), lambda v: calls.append(1) or v["n"]),
        Repeat("known", Integer(), 2, initial=(7, 8)),
    ).start(profile)
    execution.next_destination()
    execution.retain()
    result = execution.finish(terminated=True)
    assert result.values == (2, UNCHANGED, (7, 8))
    assert calls == []
    assert [item.path for item in result.destinations] == [
        ("n",),
        ("known", 0),
        ("known", 1),
    ]
    assert [item.path for item in result.unexpanded_groups] == [("x",)]


def test_entered_dynamic_extent_is_retained_on_termination(profile):
    execution = ReadPlan(
        Field("n", Integer()), Repeat("x", Integer(), lambda v: v["n"], initial=(7, 8))
    ).start(profile)
    execution.next_destination()
    execution.assign(2)
    execution.next_destination()
    execution.assign(4)
    result = execution.finish(terminated=True)
    assert result.values == (2, (4, 8))


def test_nested_unentered_dependencies_remain_aggregate_markers(profile):
    calls = []
    plan = ReadPlan(
        Repeat(
            "rows",
            ReadPlan(
                Field("n", Integer(), 1),
                Repeat("x", Integer(), lambda v: calls.append(1) or v["n"]),
            ),
            2,
        )
    )
    execution = plan.start(profile)
    assert execution.next_destination().path == ("rows", 0, "n")
    result = execution.finish(IOCondition.EOF)
    assert result.values == (((UNDEFINED, UNDEFINED), (UNDEFINED, UNDEFINED)),)
    assert calls == []
    assert [item.path for item in result.unexpanded_groups] == [
        ("rows", 0, "x"),
        ("rows", 1, "x"),
    ]


def test_transfer_protocol_and_reentrancy(profile):
    execution = ReadPlan.from_types(Integer()).start(profile)
    with pytest.raises(ReaderStateError):
        execution.assign(1)
    with pytest.raises(ReaderStateError):
        execution.finish()
    pending = execution.next_destination()
    with pytest.raises(FrozenInstanceError):
        pending.initial = 0
    with pytest.raises(ReaderStateError):
        execution.next_destination()
    with pytest.raises(ValueError):
        execution.assign(UNDEFINED)
    with pytest.raises(TypeError):
        execution.assign(True)
    execution.assign(1)
    assert execution.next_destination() is None
    assert execution.next_destination() is None
    execution.finish()
    with pytest.raises(ReaderStateError):
        execution.finish()

    def reenter(values):
        recursive.finish(terminated=True)
        return 0

    recursive = ReadPlan(Repeat("x", Integer(), reenter)).start(profile)
    with pytest.raises(ReadPlanError, match="re-enter"):
        recursive.next_destination()
    eor = ReadPlan().start(profile)
    with pytest.raises(UnsupportedFeatureError):
        eor.finish(IOCondition.EOR)


def test_read_context_exposes_no_undefined_values():
    with pytest.raises(ValueError):
        ReadContext({"n": UNDEFINED})
    context = ReadContext({"n": 2})
    with pytest.raises(FrozenInstanceError):
        context._values = {}
    with pytest.raises(ReadPlanError):
        context["missing"]


def test_completed_earlier_groups_can_supply_later_dependencies(profile):
    plan = ReadPlan(
        Repeat("sizes", Integer(), 2),
        Repeat("values", Integer(), lambda v: sum(v["sizes"])),
    )
    result, _ = transfer(plan, profile, (1, 2, 4, 5, 6))
    assert result.values == ((1, 2), (4, 5, 6))
    execution = plan.start(profile)
    execution.next_destination()
    execution.retain()
    execution.next_destination()
    execution.assign(2)
    with pytest.raises(ReadPlanError):
        execution.next_destination()


def test_initial_markers_propagate_to_nested_fixed_groups_on_termination(profile):
    execution = ReadPlan(
        Repeat(
            "rows",
            ReadPlan(
                Field("n", Integer(), 4),
                Repeat("x", Integer(), 2, initial=(1, 2)),
            ),
            2,
            initial=UNDEFINED,
        )
    ).start(profile)
    assert execution.finish(terminated=True).values == (
        ((UNDEFINED, (UNDEFINED, UNDEFINED)), (UNDEFINED, (UNDEFINED, UNDEFINED))),
    )
