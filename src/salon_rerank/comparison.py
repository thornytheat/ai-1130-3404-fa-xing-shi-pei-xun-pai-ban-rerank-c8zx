from .workflow import run


def compare(original: dict, amendment: dict) -> dict:
    baseline, revised = run(original), run(amendment)
    entries = []
    for prior, update in zip(baseline["stages"], revised["stages"], strict=True):
        if prior["output_sha256"] != update["output_sha256"]:
            entries.append(
                {
                    "stage": prior["stage"],
                    "before": prior["data"],
                    "after": update["data"],
                }
            )
    before, after = baseline["result"], revised["result"]
    return dict(
        before=before,
        after=after,
        changes=entries,
        first_changed_stage=entries[0]["stage"] if entries else None,
        decisions_differ=before["decision"] != after["decision"],
        action=business_action(before, after),
    )


def business_action(before, after):
    previous = {
        person["id"]: person["station"] for person in before["handoff"]["checkin"]
    }
    scheduled = {
        person["id"]: person["station"] for person in after["handoff"]["checkin"]
    }
    canceled = sorted(
        person
        for person, station in previous.items()
        if scheduled.get(person) != station
    )
    invitations = [
        {"apprentice": person, "station": station}
        for person, station in sorted(scheduled.items())
        if previous.get(person) != station
    ]
    return {
        "cancel_station_signins": canceled,
        "send_station_invitations": invitations,
        "class_status": after["decision"],
        "carry_forward": after["handoff"]["carry_forward"],
    }
