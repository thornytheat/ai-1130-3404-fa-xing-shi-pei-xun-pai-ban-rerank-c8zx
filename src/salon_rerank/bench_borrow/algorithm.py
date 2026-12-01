from collections import Counter

from ..receipt import digest
from .contracts import BenchBorrowRequest, ShiftDocument

VERSION_CONFLICT = "version-conflict"
LENDER_CAPACITY = "lender-capacity-exceeded"
NO_BORROW_DEMAND = "no-borrow-demand"
NO_ELIGIBLE_WAITER = "no-eligible-waiter"

# 候补落位失败原因
REASON_CREDENTIAL = "credential-invalid"
REASON_SKILL_MISMATCH = "skill-mismatch"
REASON_NO_SEAT = "no-borrowed-seat"


def shift_versions(shift: ShiftDocument) -> dict[str, str]:
    source = {
        "shift_id": shift.shift_id,
        "day": shift.day,
        "minimum": shift.minimum,
        "capacity_rows": shift.capacity_rows,
        "scheduled": shift.scheduled,
        "queued": shift.queued,
    }
    return {shift.shift_id: digest(source)}


def _retained_shift(shift: ShiftDocument) -> dict:
    return {
        "shift_id": shift.shift_id,
        "placement": [
            {
                "id": person["id"],
                "shop": person["shop"],
                "station": person["station"],
                "bench_origin": shift.shift_id,
            }
            for person in shift.scheduled
        ],
        "retained_original": True,
    }


def _empty_handoff() -> dict:
    return {
        "notify_shops": [],
        "changed_stations": 0,
        "borrowed_seats": 0,
    }


def _version_conflict(request: BenchBorrowRequest) -> dict | None:
    conflicts = []
    for shift in (request.lender, request.borrower):
        current = shift_versions(shift)[shift.shift_id]
        baseline = request.baseline_versions[shift.shift_id]
        if current != baseline:
            conflicts.append(
                {
                    "shift_id": shift.shift_id,
                    "baseline_version": baseline,
                    "current_version": current,
                }
            )
    if not conflicts:
        return None
    return {
        "decision": "issue-failed",
        "reason": VERSION_CONFLICT,
        "rejected_borrow": True,
        "stale_shifts": conflicts,
        "shifts": [
            _retained_shift(shift) for shift in (request.lender, request.borrower)
        ],
        "borrowed_benches": [],
        "handoff": _empty_handoff(),
    }


def _credential_index(shift: ShiftDocument) -> dict[str, int]:
    return {person["id"]: person["expires"] for person in shift.qualified}


def _class_floor_reserve(shift: ShiftDocument) -> int:
    # 正式名单已达到开班门槛则无需再留位；否则每个工位保留补到门槛的余量
    return max(0, shift.minimum - len(shift.scheduled))


def _lendable_seats(shift: ShiftDocument) -> dict[str, int]:
    occupied = Counter(person["station"] for person in shift.scheduled)
    reserve = _class_floor_reserve(shift)
    spare: dict[str, int] = {}
    for row in shift.capacity_rows:
        free = row["seats"] - occupied.get(row["station"], 0)
        # 借出后仍须撑起原班最低开课人数：先占满正式名单，再保留开班余量
        lendable = max(0, free - reserve)
        if lendable:
            spare[row["station"]] = lendable
    return spare


def _refused(
    request: BenchBorrowRequest,
    reason: str,
    *,
    lender_spare: dict[str, int],
    required: int,
) -> dict:
    return {
        "decision": "issue-failed",
        "reason": reason,
        "rejected_borrow": True,
        "shifts": [
            _retained_shift(shift) for shift in (request.lender, request.borrower)
        ],
        "borrowed_benches": [],
        "handoff": _empty_handoff(),
        "capacity_check": {
            "lendable_seats": dict(sorted(lender_spare.items())),
            "required_seats": required,
            "lender_minimum": request.lender.minimum,
            "lender_scheduled": len(request.lender.scheduled),
            "class_floor_reserve": _class_floor_reserve(request.lender),
        },
    }


def calculate(request: BenchBorrowRequest) -> dict:
    conflict = _version_conflict(request)
    if conflict is not None:
        return conflict

    lender, borrower = request.lender, request.borrower
    credentials = _credential_index(borrower)
    lender_station_kinds = {row["station"] for row in lender.capacity_rows}

    ranked_waiters = sorted(
        borrower.queued,
        key=lambda person: (-person["priority"], person["id"]),
    )

    # 借来的台只认证照有效（培训当日仍未过期）且台种能练对应项目的候补学徒
    eligible, excluded = [], []
    for person in ranked_waiters:
        expires = credentials.get(person["id"])
        if expires is None or expires < borrower.day:
            excluded.append({"id": person["id"], "reason": REASON_CREDENTIAL})
        elif person["station"] not in lender_station_kinds:
            excluded.append({"id": person["id"], "reason": REASON_SKILL_MISMATCH})
        else:
            eligible.append(person)

    lender_spare = _lendable_seats(lender)
    if not ranked_waiters:
        return _refused(
            request, NO_BORROW_DEMAND, lender_spare=lender_spare, required=0
        )
    if not eligible:
        return _refused(
            request, NO_ELIGIBLE_WAITER, lender_spare=lender_spare, required=0
        )

    required = len(eligible)
    if sum(lender_spare.values()) < required:
        # 借出后容量撑不起原班开课：整笔借台拒绝，两班保留原版
        return _refused(
            request,
            LENDER_CAPACITY,
            lender_spare=lender_spare,
            required=required,
        )

    spare = dict(lender_spare)
    borrowed: list[dict] = []
    seated_ids: set[str] = set()
    for person in eligible:
        station = person["station"]
        if spare.get(station, 0) <= 0:
            excluded.append({"id": person["id"], "reason": REASON_NO_SEAT})
            continue
        spare[station] -= 1
        borrowed.append(
            {
                "id": person["id"],
                "shop": person["shop"],
                "station": station,
                "bench_origin": lender.shift_id,
            }
        )
        seated_ids.add(person["id"])

    if not borrowed:
        return _refused(
            request,
            LENDER_CAPACITY,
            lender_spare=lender_spare,
            required=required,
        )

    lender_placement = [
        {
            "id": person["id"],
            "shop": person["shop"],
            "station": person["station"],
            "bench_origin": lender.shift_id,
        }
        for person in lender.scheduled
    ]
    borrowed_by_station = Counter(person["station"] for person in borrowed)
    borrower_placement = [
        {
            "id": person["id"],
            "shop": person["shop"],
            "station": person["station"],
            "bench_origin": borrower.shift_id,
        }
        for person in borrower.scheduled
    ] + borrowed

    remaining_queue = [
        {"id": person["id"], "reason": person["reason"]}
        for person in ranked_waiters
        if person["id"] not in seated_ids
    ]
    # 被证照/台种/容量拦下的学徒在借台单上显式标注原因
    reason_lookup = {row["id"]: row["reason"] for row in excluded}
    for row in remaining_queue:
        row["borrow_reason"] = reason_lookup.get(row["id"], REASON_NO_SEAT)

    borrowed_benches = [
        {
            "station": station,
            "seats": seats,
            "from_shift": lender.shift_id,
            "to_shift": borrower.shift_id,
        }
        for station, seats in sorted(borrowed_by_station.items())
    ]
    handoff = {
        "notify_shops": sorted({person["shop"] for person in borrowed}),
        "changed_stations": len(borrowed_benches),
        "borrowed_seats": len(borrowed),
        "send_station_invitations": [
            {"apprentice": person["id"], "station": person["station"]}
            for person in borrowed
        ],
    }
    return {
        "decision": "borrow-order-issued",
        "reason": "eligible-waiters-seated",
        "rejected_borrow": False,
        "shifts": [
            {
                "shift_id": lender.shift_id,
                "placement": lender_placement,
                "retained_original": True,
            },
            {
                "shift_id": borrower.shift_id,
                "placement": borrower_placement,
                "retained_original": False,
                "waitlist": remaining_queue,
            },
        ],
        "borrowed_benches": borrowed_benches,
        "handoff": handoff,
        "capacity_check": {
            "lendable_seats": dict(sorted(lender_spare.items())),
            "required_seats": required,
            "lender_minimum": lender.minimum,
            "lender_scheduled": len(lender.scheduled),
            "class_floor_reserve": _class_floor_reserve(lender),
            "remaining_spare": dict(sorted(spare.items())),
        },
    }


def make_bench_borrow_receipt(
    request: BenchBorrowRequest, output: dict
) -> dict:
    lender, borrower = request.lender, request.borrower
    borrowed_seats = output["handoff"]["borrowed_seats"]
    if output["decision"] == "borrow-order-issued":
        borrower_shift = next(
            shift
            for shift in output["shifts"]
            if shift["shift_id"] == borrower.shift_id
        )
        if len(borrower_shift["placement"]) != len(borrower.scheduled) + borrowed_seats:
            raise ValueError("bench_borrow 结果无法与业务输入对账")
        if borrowed_seats != sum(
            row["seats"] for row in output["borrowed_benches"]
        ):
            raise ValueError("借台席位与借台明细不一致")
    else:
        for shift in output["shifts"]:
            source = (
                lender if shift["shift_id"] == lender.shift_id else borrower
            )
            if len(shift["placement"]) != len(source.scheduled):
                raise ValueError("拒单后两班必须保留原版工位和名单")
    return {
        "decision": output["decision"],
        "rejected_borrow": output["rejected_borrow"],
        "borrowed_seats": borrowed_seats,
        "borrowed_station_kinds": [
            row["station"] for row in output["borrowed_benches"]
        ],
        "notified_shops": output["handoff"]["notify_shops"],
        "changed_stations": output["handoff"]["changed_stations"],
        "lender_shift": lender.shift_id,
        "borrower_shift": borrower.shift_id,
        "borrower_waitlist_head": next(
            (
                person["id"]
                for person in sorted(
                    borrower.queued, key=lambda p: (-p["priority"], p["id"])
                )
            ),
            None,
        ),
        "lender_lendable_seats": sum(_lendable_seats(lender).values()),
    }
