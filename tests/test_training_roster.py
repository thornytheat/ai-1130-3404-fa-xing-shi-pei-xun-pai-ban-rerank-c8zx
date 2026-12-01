from copy import deepcopy

import pytest

from salon_rerank.training_roster.contracts import StageInputError
from salon_rerank.training_roster.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "scheduled": [
        {"id": "BO", "shop": "West", "station": "cut", "priority": 31},
        {"id": "CA", "shop": "North", "station": "cut", "priority": 23},
    ],
    "queued": [{"id": "AN", "reason": "shop-limit"}],
    "expired": [],
    "no_station": [],
    "minimum": 2,
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_training_roster_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "decision") == "open-class"
    assert value_at(data, "handoff.roster_by_station.cut") == ["BO", "CA"]
    assert value_at(data, "handoff.carry_forward") == []
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_near_minimum_promotes_no_partial_checkin(inputs):
    change = {"minimum": 3}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "decision") == "defer-class"
    assert value_at(data, "handoff.checkin") == []
    assert value_at(data, "handoff.carry_forward") == ["BO", "CA"]
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_credential_has_its_own_queue(inputs):
    change = {"expired": [{"id": "DO", "expired_by": 1}]}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "decision") == "open-class"
    assert value_at(data, "handoff.renewals.0.id") == "DO"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_open_at_exact_threshold(inputs):
    change = {"minimum": 2}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "decision") == "open-class"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_scheduled_is_a_contract_failure(inputs):
    inputs.pop("scheduled")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "training_roster"
    assert invalid.value.fields == [{"field": "scheduled", "kind": "missing"}]
    assert "scheduled" in schema()["required"]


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
