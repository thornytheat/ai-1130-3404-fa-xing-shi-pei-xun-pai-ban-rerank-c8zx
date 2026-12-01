from copy import deepcopy

import pytest

from salon_rerank.bench_borrow.algorithm import shift_versions
from salon_rerank.bench_borrow.contracts import ShiftDocument, StageInputError
from salon_rerank.bench_borrow.service import execute, inspect, schema
from conftest import value_at


LENDER = {
    "shift_id": "shift-A",
    "day": 20,
    "minimum": 2,
    "capacity_rows": [
        {"station": "cut", "seats": 5},
        {"station": "perm", "seats": 3},
    ],
    "scheduled": [
        {"id": "A1", "shop": "West", "station": "cut", "priority": 31},
        {"id": "A2", "shop": "North", "station": "cut", "priority": 28},
        {"id": "A3", "shop": "East", "station": "perm", "priority": 20},
    ],
    "queued": [],
    "qualified": [
        {"id": "A1", "expires": 25, "station": "cut"},
        {"id": "A2", "expires": 22, "station": "cut"},
        {"id": "A3", "expires": 30, "station": "perm"},
    ],
}

BORROWER = {
    "shift_id": "shift-B",
    "day": 20,
    "minimum": 2,
    "capacity_rows": [{"station": "dye", "seats": 2}],
    "scheduled": [
        {"id": "B1", "shop": "South", "station": "dye", "priority": 29},
        {"id": "B2", "shop": "North", "station": "dye", "priority": 24},
    ],
    "queued": [
        {"id": "B3", "shop": "West", "station": "cut", "priority": 27, "reason": "station-full"},
        {"id": "B4", "shop": "South", "station": "cut", "priority": 22, "reason": "station-full"},
        {"id": "B5", "shop": "East", "station": "perm", "priority": 18, "reason": "station-full"},
        {"id": "B6", "shop": "West", "station": "cut", "priority": 12, "reason": "shop-limit"},
    ],
    "qualified": [
        {"id": "B1", "expires": 21, "station": "dye"},
        {"id": "B2", "expires": 26, "station": "dye"},
        {"id": "B3", "expires": 24, "station": "cut"},
        {"id": "B4", "expires": 19, "station": "cut"},
        {"id": "B5", "expires": 28, "station": "perm"},
        {"id": "B6", "expires": 30, "station": "cut"},
    ],
}


def reversion(document, side):
    shift = document[side]
    document["baseline_versions"][shift["shift_id"]] = shift_versions(
        ShiftDocument.model_validate(shift)
    )[shift["shift_id"]]


@pytest.fixture
def inputs():
    document = {"lender": deepcopy(LENDER), "borrower": deepcopy(BORROWER)}
    document["baseline_versions"] = {
        "shift-A": shift_versions(ShiftDocument.model_validate(document["lender"]))[
            "shift-A"
        ],
        "shift-B": shift_versions(
            ShiftDocument.model_validate(document["borrower"])
        )["shift-B"],
    }
    return document


def test_borrow_order_seats_only_credential_valid_skill_matched_waiters(inputs):
    data = execute(inputs)
    assert value_at(data, "decision") == "borrow-order-issued"
    assert value_at(data, "rejected_borrow") is False
    # B4 证照在培训日前过期，不得借台；B3/B6 落 cut，B5 落 perm
    borrower_shift = next(
        shift for shift in data["shifts"] if shift["shift_id"] == "shift-B"
    )
    seated = {row["id"]: row for row in borrower_shift["placement"]}
    assert set(seated) == {"B1", "B2", "B3", "B5", "B6"}
    assert seated["B3"]["bench_origin"] == "shift-A"
    assert seated["B5"]["station"] == "perm"
    waitlist = borrower_shift["waitlist"]
    assert waitlist == [
        {"id": "B4", "reason": "station-full", "borrow_reason": "credential-invalid"}
    ]
    recorded = inspect(inputs)
    assert recorded["data"] == data
    assert recorded["observations"]["borrowed_seats"] == 3


def test_borrow_order_documents_both_shifts_placement_and_bench_origin(inputs):
    data = execute(inputs)
    lender_shift, borrower_shift = data["shifts"]
    assert lender_shift["shift_id"] == "shift-A"
    assert lender_shift["retained_original"] is True
    assert {row["id"] for row in lender_shift["placement"]} == {"A1", "A2", "A3"}
    assert all(row["bench_origin"] == "shift-A" for row in lender_shift["placement"])
    original_b = [row for row in borrower_shift["placement"] if row["id"] in {"B1", "B2"}]
    assert all(row["bench_origin"] == "shift-B" for row in original_b)
    borrowed_rows = [row for row in borrower_shift["placement"] if row["id"] not in {"B1", "B2"}]
    assert all(row["bench_origin"] == "shift-A" for row in borrowed_rows)
    assert data["borrowed_benches"] == [
        {"station": "cut", "seats": 2, "from_shift": "shift-A", "to_shift": "shift-B"},
        {"station": "perm", "seats": 1, "from_shift": "shift-A", "to_shift": "shift-B"},
    ]


def test_handoff_limits_store_notifications_to_changed_shops(inputs):
    data = execute(inputs)
    handoff = data["handoff"]
    # 受影响门店只去重列出实际有学徒调台的门店
    assert handoff["notify_shops"] == ["East", "West"]
    assert handoff["changed_stations"] == 2
    assert handoff["borrowed_seats"] == 3
    assert handoff["send_station_invitations"] == [
        {"apprentice": "B3", "station": "cut"},
        {"apprentice": "B5", "station": "perm"},
        {"apprentice": "B6", "station": "cut"},
    ]


def test_lender_class_minimum_blocks_over_lending(inputs):
    # 正式名单 3 人、门槛 2、容量正好等于占用：无台可借
    inputs["lender"]["capacity_rows"] = [
        {"station": "cut", "seats": 2},
        {"station": "perm", "seats": 1},
    ]
    reversion(inputs, "lender")
    data = execute(inputs)
    assert value_at(data, "decision") == "issue-failed"
    assert value_at(data, "reason") == "lender-capacity-exceeded"
    assert value_at(data, "rejected_borrow") is True
    assert value_at(data, "borrowed_benches") == []
    # 整笔拒绝，两班各自保留原版工位和名单
    for shift, source in zip(data["shifts"], (LENDER, BORROWER), strict=True):
        assert shift["retained_original"] is True
        assert [row["id"] for row in shift["placement"]] == [
            row["id"] for row in source["scheduled"]
        ]
    assert data["capacity_check"]["required_seats"] == 3
    assert data["capacity_check"]["lendable_seats"] == {}


def test_spare_seats_reserve_the_lender_class_floor(inputs):
    # cut 容量 4、占 2；门槛 2 已满足，无需再预留，cut 可借 2
    inputs["lender"]["capacity_rows"] = [
        {"station": "cut", "seats": 4},
        {"station": "perm", "seats": 3},
    ]
    reversion(inputs, "lender")
    data = execute(inputs)
    assert data["decision"] == "borrow-order-issued"
    assert data["capacity_check"]["lendable_seats"] == {"cut": 2, "perm": 2}


def test_station_specific_shortage_marks_waiter_with_reason(inputs):
    # cut 仅余 1 个可借席位，B3 先到先得，B6 留候补并标注无台可借
    inputs["lender"]["capacity_rows"] = [
        {"station": "cut", "seats": 3},
        {"station": "perm", "seats": 3},
    ]
    reversion(inputs, "lender")
    data = execute(inputs)
    assert data["decision"] == "borrow-order-issued"
    waitlist = next(
        shift for shift in data["shifts"] if shift["shift_id"] == "shift-B"
    )["waitlist"]
    assert {row["id"]: row["borrow_reason"] for row in waitlist} == {
        "B4": "credential-invalid",
        "B6": "no-borrowed-seat",
    }


def test_expired_credential_cannot_take_a_borrowed_bench(inputs):
    # 将 B3 证照改为过期，高分也不能上借来的台
    for row in inputs["borrower"]["qualified"]:
        if row["id"] == "B3":
            row["expires"] = 1
    reversion(inputs, "borrower")
    data = execute(inputs)
    seated = {
        row["id"]
        for shift in data["shifts"]
        if shift["shift_id"] == "shift-B"
        for row in shift["placement"]
    }
    assert "B3" not in seated
    waitlist = next(
        shift for shift in data["shifts"] if shift["shift_id"] == "shift-B"
    )["waitlist"]
    assert next(row for row in waitlist if row["id"] == "B3")[
        "borrow_reason"
    ] == "credential-invalid"


def test_skill_mismatch_is_not_substituted_with_another_bench(inputs):
    # 候补全部申请 lender 未开设的台种
    for row in inputs["borrower"]["queued"]:
        row["station"] = "wax"
    reversion(inputs, "borrower")
    data = execute(inputs)
    assert data["decision"] == "issue-failed"
    assert data["reason"] == "no-eligible-waiter"
    assert data["handoff"]["borrowed_seats"] == 0


def test_no_waitlist_means_no_borrow_demand(inputs):
    inputs["borrower"]["queued"] = []
    inputs["borrower"]["qualified"] = [
        row for row in inputs["borrower"]["qualified"] if row["id"] in {"B1", "B2"}
    ]
    reversion(inputs, "borrower")
    data = execute(inputs)
    assert data["decision"] == "issue-failed"
    assert data["reason"] == "no-borrow-demand"
    assert all(shift["retained_original"] for shift in data["shifts"])


def test_amended_original_order_fails_issuance_and_keeps_both_rosters(inputs):
    inputs["borrower"]["day"] = 21
    data = execute(inputs)
    assert data["decision"] == "issue-failed"
    assert data["reason"] == "version-conflict"
    assert [row["shift_id"] for row in data["stale_shifts"]] == ["shift-B"]
    stale = data["stale_shifts"][0]
    assert stale["baseline_version"] != stale["current_version"]
    assert len(stale["current_version"]) == 64
    assert data["borrowed_benches"] == []
    assert data["handoff"] == {
        "notify_shops": [],
        "changed_stations": 0,
        "borrowed_seats": 0,
    }
    for shift in data["shifts"]:
        assert shift["retained_original"] is True


def test_either_shifted_version_blocks_the_borrow_order(inputs):
    inputs["lender"]["minimum"] = 3
    data = execute(inputs)
    assert data["reason"] == "version-conflict"
    assert [row["shift_id"] for row in data["stale_shifts"]] == ["shift-A"]


def test_missing_field_is_a_contract_failure(inputs):
    inputs["lender"].pop("minimum")
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "bench_borrow"
    assert invalid.value.fields == [{"field": "lender.minimum", "kind": "missing"}]
    assert set(schema()["required"]) == {"lender", "borrower", "baseline_versions"}


def test_overlapping_station_kinds_are_rejected(inputs):
    inputs["borrower"]["capacity_rows"] = [{"station": "cut", "seats": 2}]
    with pytest.raises(StageInputError) as invalid:
        execute(inputs)
    assert invalid.value.stage == "bench_borrow"
    assert invalid.value.fields


def test_same_apprentice_in_both_shifts_is_rejected(inputs):
    inputs["borrower"]["scheduled"][0]["id"] = "A1"
    with pytest.raises(StageInputError):
        execute(inputs)


def test_baseline_version_must_cover_both_shifts(inputs):
    inputs["baseline_versions"].pop("shift-A")
    with pytest.raises(StageInputError):
        execute(inputs)


def test_reinspection_preserves_the_original_document(inputs):
    original = deepcopy(inputs)
    first = inspect(inputs)
    reordered = dict(reversed(tuple(inputs.items())))
    second = inspect({**reordered, "unrelated_document_reference": "R-extern"})
    assert first == second
    assert inputs == original
    assert len(first["input_sha256"]) == 64
    assert len(first["output_sha256"]) == 64
    assert first["outputs"] == sorted(first["data"])


def test_result_edits_do_not_contaminate_a_second_review(inputs):
    prior = inspect(inputs)
    expected = deepcopy(prior)
    prior["data"].clear()
    prior["observations"].clear()
    assert inspect(inputs) == expected
    assert set(expected["inputs"]) == inputs.keys()
