from copy import deepcopy

import pytest

from salon_rerank.skill_priority.contracts import StageInputError
from salon_rerank.skill_priority.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "qualified": [
        {
            "expires": 10,
            "gap": 4,
            "id": "AN",
            "shop": "West",
            "station": "cut",
            "wait": 9,
        },
        {
            "expires": 14,
            "gap": 5,
            "id": "BO",
            "shop": "West",
            "station": "cut",
            "wait": 8,
        },
        {
            "expires": 15,
            "gap": 3,
            "id": "CA",
            "shop": "North",
            "station": "cut",
            "wait": 7,
        },
    ]
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_skill_priority_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "prioritized.0.id") == "BO"
    assert value_at(data, "prioritized.0.priority") == 31
    assert value_at(data, "prioritized.2.id") == "CA"
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_long_queue_does_not_get_unbounded_credit(inputs):
    change = {
        "qualified": [
            {
                "id": "OLD",
                "shop": "X",
                "expires": 15,
                "wait": 120,
                "gap": 0,
                "station": "cut",
            },
            {
                "id": "NEW",
                "shop": "Y",
                "expires": 15,
                "wait": 9,
                "gap": 5,
                "station": "cut",
            },
        ]
    }
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "prioritized.0.id") == "NEW"
    assert value_at(data, "prioritized.1.wait_credit") == 14
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_tied_scores_use_longer_wait(inputs):
    change = {
        "qualified": [
            {
                "id": "B",
                "shop": "Y",
                "expires": 15,
                "wait": 3,
                "gap": 0,
                "station": "cut",
            },
            {
                "id": "A",
                "shop": "X",
                "expires": 15,
                "wait": 0,
                "gap": 2,
                "station": "cut",
            },
        ]
    }
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "prioritized.0.id") == "B"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_no_valid_apprentice_produces_empty_rank(inputs):
    change = {"qualified": []}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "prioritized") == []
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_qualified_is_a_contract_failure(inputs):
    inputs.pop("qualified")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "skill_priority"
    assert invalid.value.fields == [{"field": "qualified", "kind": "missing"}]
    assert "qualified" in schema()["required"]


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
