from .contracts import TrainingRoster


def calculate(request: TrainingRoster) -> dict:
    scheduled = request.scheduled
    queued = request.queued
    expired = request.expired
    no_station = request.no_station
    minimum = request.minimum
    confirmed = len(scheduled) >= minimum
    by_station = {}
    if confirmed:
        for assigned in scheduled:
            key = assigned["station"]
            by_station.setdefault(key, []).append(assigned["id"])
    return {
        "decision": "open-class" if confirmed else "defer-class",
        "reason": "min-attendance-met" if confirmed else "not-enough-apprentices",
        "handoff": {
            "checkin": scheduled if confirmed else [],
            "roster_by_station": by_station,
            "carry_forward": [] if confirmed else [x["id"] for x in scheduled],
            "waitlisted": queued,
            "renewals": expired,
            "unsupported": no_station,
        },
    }


def make_training_roster_receipt(request: TrainingRoster, output: dict) -> dict:
    if not (len(output["handoff"]["checkin"]) in (0, len(request.scheduled))):
        raise ValueError("training_roster 结果无法与业务输入对账")
    return {
        "provisional": len(request.scheduled),
        "issued": len(output["handoff"]["checkin"]),
        "minimum_attendance": request.minimum,
        "course_below_minimum": max(0, request.minimum - len(request.scheduled)),
        "attendance_workbenches": sorted(output["handoff"]["roster_by_station"]),
        "credential_followups": [row["id"] for row in output["handoff"]["renewals"]],
        "unsupported_skill_followups": [
            row["id"] for row in output["handoff"]["unsupported"]
        ],
        "future_course_rollover": output["handoff"]["carry_forward"],
    }
