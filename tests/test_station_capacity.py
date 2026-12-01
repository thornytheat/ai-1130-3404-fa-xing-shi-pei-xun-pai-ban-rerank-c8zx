from copy import deepcopy

import pytest

from salon_rerank.station_capacity.contracts import StageInputError
from salon_rerank.station_capacity.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "prioritized": [
        {
            "expires": 14,
            "gap": 5,
            "id": "BO",
            "shop": "West",
            "station": "cut",
            "wait": 8,
            "priority": 31,
            "wait_credit": 8,
        },
        {
            "expires": 10,
            "gap": 4,
            "id": "AN",
            "shop": "West",
            "station": "cut",
            "wait": 9,
            "priority": 30,
            "wait_credit": 9,
        },
        {
            "expires": 15,
            "gap": 3,
            "id": "CA",
            "shop": "North",
            "station": "cut",
            "wait": 7,
            "priority": 23,
            "wait_credit": 7,
        },
    ],
    "stations": [{"kind": "cut", "seats": 2}],
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_station_capacity_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "schedule_pool.0.id") == "BO"
    assert value_at(data, "capacity_rows.0.seats") == 2
    assert value_at(data, "no_station") == []
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_empty_station_does_not_reserve_waiters(inputs):
    change = {"stations": [{"kind": "cut", "seats": 0}]}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "schedule_pool") == []
    assert value_at(data, "no_station.0.id") == "BO"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_wrong_station_does_not_substitute_equipment(inputs):
    change = {"stations": [{"kind": "dye", "seats": 5}]}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "schedule_pool") == []
    assert value_at(data, "capacity_rows.0.station") == "dye"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_no_rows_does_not_discard_available_capacity(inputs):
    change = {"prioritized": []}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "schedule_pool") == []
    assert value_at(data, "capacity_rows.0.seats") == 2
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_prioritized_is_a_contract_failure(inputs):
    inputs.pop("prioritized")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "station_capacity"
    assert invalid.value.fields == [{"field": "prioritized", "kind": "missing"}]
    assert "prioritized" in schema()["required"]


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
