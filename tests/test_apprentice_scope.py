from copy import deepcopy

import pytest

from salon_rerank.apprentice_scope.contracts import StageInputError
from salon_rerank.apprentice_scope.service import execute, inspect, schema
from conftest import value_at


DOCUMENT = {
    "applications": [
        {
            "id": "AN",
            "shop": "West",
            "expires": 10,
            "wait": 9,
            "gap": 4,
            "station": "cut",
        },
        {
            "id": "BO",
            "shop": "West",
            "expires": 14,
            "wait": 8,
            "gap": 5,
            "station": "cut",
        },
        {
            "id": "CA",
            "shop": "North",
            "expires": 15,
            "wait": 7,
            "gap": 3,
            "station": "cut",
        },
    ],
    "day": 10,
}


@pytest.fixture
def inputs():
    return deepcopy(DOCUMENT)


def test_apprentice_scope_reconciles_reference_document(inputs):
    data = execute(inputs)
    assert value_at(data, "qualified.0.id") == "AN"
    assert value_at(data, "expired") == []
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]


def test_expiration_after_training_excludes_apprentice(inputs):
    change = {"day": 11}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "qualified.0.id") == "BO"
    assert value_at(data, "expired.0.expired_by") == 1
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_all_expired_remain_auditable(inputs):
    change = {"day": 20}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "qualified") == []
    assert value_at(data, "expired.2.id") == "CA"
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_empty_applications_are_valid(inputs):
    change = {"applications": []}
    inputs.update(change)
    data = execute(inputs)
    assert value_at(data, "qualified") == []
    assert value_at(data, "expired") == []
    reviewed = inspect(inputs)
    assert reviewed["data"] == data
    assert reviewed["outputs"] == sorted(data)


def test_missing_applications_is_a_contract_failure(inputs):
    inputs.pop("applications")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "apprentice_scope"
    assert invalid.value.fields == [{"field": "applications", "kind": "missing"}]
    assert "applications" in schema()["required"]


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
