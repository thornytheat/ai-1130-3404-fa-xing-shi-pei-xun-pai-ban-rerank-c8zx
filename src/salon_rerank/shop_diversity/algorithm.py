from .contracts import ShopDiversity
from collections import Counter


def calculate(request: ShopDiversity) -> dict:
    schedule_pool = request.schedule_pool
    capacity_rows = request.capacity_rows
    per_shop = request.per_shop
    usage = Counter()
    space = {row["station"]: row["seats"] for row in capacity_rows}
    scheduled, queued = [], []
    for row in schedule_pool:
        station, shop = row["station"], row["shop"]
        if usage[shop] >= per_shop:
            reason = "shop-limit"
        elif not space.get(station, 0):
            reason = "station-full"
        else:
            scheduled.append(
                {
                    "id": row["id"],
                    "shop": shop,
                    "station": station,
                    "priority": row["priority"],
                }
            )
            space[station] -= 1
            usage[shop] += 1
            continue
        queued.append({"id": row["id"], "reason": reason})
    return {
        "scheduled": scheduled,
        "queued": queued,
        "unused_seats": sum(space.values()),
    }


def make_shop_diversity_receipt(request: ShopDiversity, output: dict) -> dict:
    if not (
        len(output["scheduled"]) + len(output["queued"]) == len(request.schedule_pool)
    ):
        raise ValueError("shop_diversity 结果无法与业务输入对账")
    return {
        "seated": len(output["scheduled"]),
        "waiting": len(output["queued"]),
        "shop_cap": request.per_shop,
        "reached_shop_cap": sorted(
            {
                r["shop"]
                for r in output["scheduled"]
                if sum(x["shop"] == r["shop"] for x in output["scheduled"])
                == request.per_shop
            }
        ),
        "restricted_shop_waiters": [
            r["id"] for r in output["queued"] if r["reason"] == "shop-limit"
        ],
        "station_waiters": [
            r["id"] for r in output["queued"] if r["reason"] == "station-full"
        ],
        "empty_workstations": output["unused_seats"],
        "seated_priority_mass": sum(row["priority"] for row in output["scheduled"]),
    }
