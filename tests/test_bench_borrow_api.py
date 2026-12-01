import io
import json
from copy import deepcopy

from salon_rerank.cli import main
from salon_rerank.documents import read_file
from salon_rerank.bench_borrow.algorithm import shift_versions
from salon_rerank.bench_borrow.contracts import ShiftDocument
from salon_rerank.bench_borrow.service import execute, inspect

from pathlib import Path

import pytest

SAMPLE = Path(__file__).resolve().parents[1] / "sample_data" / "bench_borrow.json"
EXCEPTION_SAMPLE = (
    Path(__file__).resolve().parents[1] / "sample_data" / "bench_borrow_exception.json"
)


@pytest.fixture
def borrow_case():
    return read_file(SAMPLE)


def test_schema_and_inspect_routes_are_published(client):
    schema = client.get("/api/bench_borrow/schema")
    assert schema.status_code == 200
    body = schema.json()
    assert body["stage"] == "bench_borrow"
    assert set(body["required"]) == {"lender", "borrower", "baseline_versions"}


def test_inspect_route_matches_the_service(client, borrow_case):
    response = client.post("/api/bench_borrow/inspect", json={"values": borrow_case})
    assert response.status_code == 200
    assert response.json() == inspect(borrow_case)


def test_issue_route_returns_the_signed_borrow_order(client, borrow_case):
    response = client.post("/api/bench-borrow", json=borrow_case)
    assert response.status_code == 200
    assert response.json() == execute(borrow_case)
    assert response.json()["decision"] == "borrow-order-issued"


def test_exception_sample_is_rejected_for_lender_capacity(client):
    document = read_file(EXCEPTION_SAMPLE)
    response = client.post("/api/bench-borrow", json=document)
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "issue-failed"
    assert body["reason"] == "lender-capacity-exceeded"
    assert all(shift["retained_original"] for shift in body["shifts"])


def test_version_conflict_remains_a_business_outcome_not_a_422(client, borrow_case):
    borrow_case["borrower"]["day"] += 1
    response = client.post("/api/bench-borrow", json=borrow_case)
    assert response.status_code == 200
    assert response.json()["reason"] == "version-conflict"


def test_contract_failure_returns_structured_422(client, borrow_case):
    del borrow_case["lender"]["minimum"]
    response = client.post("/api/bench-borrow", json=borrow_case)
    assert response.status_code == 422
    problem = response.json()["detail"]
    assert problem["stage"] == "bench_borrow"
    assert problem["code"] == "STAGE_INPUT_REJECTED"
    assert problem["fields"]


def test_cli_reads_stdin_and_returns_the_full_receipt(borrow_case, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(borrow_case)))
    status = main(["borrow-bench", "--input", "-"])
    captured = capsys.readouterr()
    assert status == 0
    assert captured.err == ""
    assert json.loads(captured.out) == inspect(borrow_case)


def test_cli_loads_the_regular_and_exception_scenarios(capsys):
    status = main(["borrow-bench", "--case", "regular"])
    assert status == 0
    assert json.loads(capsys.readouterr().out)["data"]["decision"] == "borrow-order-issued"
    status = main(["borrow-bench", "--case", "exception"])
    assert status == 0
    reply = json.loads(capsys.readouterr().out)["data"]
    assert reply["decision"] == "issue-failed"
    assert reply["reason"] == "lender-capacity-exceeded"


def test_version_digest_changes_when_the_original_order_is_edited(borrow_case):
    before = shift_versions(
        ShiftDocument.model_validate(borrow_case["borrower"])
    )["shift-B"]
    edited = deepcopy(borrow_case)
    edited["borrower"]["capacity_rows"] = [{"station": "dye", "seats": 3}]
    edited["borrower"]["scheduled"].append(
        {"id": "B9", "shop": "East", "station": "dye", "priority": 5}
    )
    edited["borrower"]["qualified"].append(
        {"id": "B9", "expires": 25, "station": "dye"}
    )
    after = shift_versions(ShiftDocument.model_validate(edited["borrower"]))["shift-B"]
    assert before != after
