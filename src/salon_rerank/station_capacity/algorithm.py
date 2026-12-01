from .contracts import StationCapacity


def calculate(request: StationCapacity) -> dict:
    prioritized = request.prioritized
    stations = request.stations
    pool, excluded = [], []
    capacity = {s["kind"]: s["seats"] for s in stations}
    for applicant in prioritized:
        if capacity.get(applicant["station"], 0) > 0:
            pool.append(applicant)
        else:
            excluded.append({"id": applicant["id"], "station": applicant["station"]})
    remaining = [
        {"station": key, "seats": value} for key, value in sorted(capacity.items())
    ]
    return {"schedule_pool": pool, "no_station": excluded, "capacity_rows": remaining}


def make_station_capacity_receipt(request: StationCapacity, output: dict) -> dict:
    if not (
        len(output["schedule_pool"]) + len(output["no_station"])
        == len(request.prioritized)
    ):
        raise ValueError("station_capacity 结果无法与业务输入对账")
    return {
        "capacity": sum(x["seats"] for x in output["capacity_rows"]),
        "open_stations": [
            row["station"] for row in output["capacity_rows"] if row["seats"] > 0
        ],
        "closed_station_kinds": [
            row["station"] for row in output["capacity_rows"] if row["seats"] == 0
        ],
        "applicant_load": {
            r["station"]: sum(
                p["station"] == r["station"] for p in output["schedule_pool"]
            )
            for r in output["capacity_rows"]
        },
        "missing_requested_skill": sorted(
            {row["station"] for row in output["no_station"]}
        ),
        "unsupported_candidates": [row["id"] for row in output["no_station"]],
        "offered_workbench_kinds": len(request.stations),
    }
