from copy import deepcopy

import pytest

from salon_rerank.shop_diversity.contracts import StageInputError
from salon_rerank.shop_diversity.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "schedule_pool": [
        {
            "expires": 14,
            "gap": 5,
            "id": "BO",
            "priority": 31,
            "shop": "West",
            "station": "cut",
            "wait": 8,
            "wait_credit": 8,
        },
        {
            "expires": 10,
            "gap": 4,
            "id": "AN",
            "priority": 30,
            "shop": "West",
            "station": "cut",
            "wait": 9,
            "wait_credit": 9,
        },
        {
            "expires": 15,
            "gap": 3,
            "id": "CA",
            "priority": 23,
            "shop": "North",
            "station": "cut",
            "wait": 7,
            "wait_credit": 7,
        },
    ],
    "capacity_rows": [{"station": "cut", "seats": 2}],
    "per_shop": 1,
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_shop_diversity_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "scheduled.0.id") == "BO"
    assert value_at(data, "scheduled.1.id") == "CA"
    assert value_at(data, "queued.0.id") == "AN"
    assert value_at(data, "unused_seats") == 0
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_backfill_a_skipped_shop_from_next_shop(inputs):
    change = {"per_shop": 2}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "scheduled.1.id") == "AN"
    assert value_at(data, "queued.0.reason") == "station-full"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_only_one_workbench_is_not_overbooked(inputs):
    change = {"capacity_rows": [{"station": "cut", "seats": 1}]}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "scheduled.0.id") == "BO"
    assert value_at(data, "queued.1.id") == "CA"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_no_eligible_people_leave_seats_open(inputs):
    change = {"schedule_pool": []}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "scheduled") == []
    assert value_at(data, "unused_seats") == 2
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_schedule_pool_is_a_contract_failure(inputs):
    inputs.pop("schedule_pool")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "shop_diversity"
    assert invalid.value.fields == [{"field": "schedule_pool", "kind": "missing"}]
    assert "schedule_pool" in schema()["required"]


def test_reinspection_preserves_the_original_document(inputs):
    original = deepcopy(inputs)
    first = inspect(inputs)
    reordered = dict(reversed(tuple(inputs.items())))
    second = inspect({**reordered, "unrelated_document_reference": "R-extern"})
    assert first == second
    assert inputs == original
    assert len(first["input_sha256"]) == 64
    assert len(first["output_sha256"]) == 64


def test_result_edits_do_not_contaminate_a_second_review(inputs):
    prior = inspect(inputs)
    expected = deepcopy(prior)
    prior["data"].clear()
    prior["observations"].clear()
    assert inspect(inputs) == expected
    assert set(expected["inputs"]) == inputs.keys()
