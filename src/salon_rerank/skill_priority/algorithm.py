from .contracts import SkillPriority


def calculate(request: SkillPriority) -> dict:
    qualified = request.qualified
    ranked = []
    for person in qualified:
        capped_wait = min(person["wait"], 14)
        priority = 2 * capped_wait + 3 * person["gap"]
        ranked.append(person | {"priority": priority, "wait_credit": capped_wait})
    ranked.sort(key=lambda row: (-row["priority"], -row["wait_credit"], row["id"]))
    return {"prioritized": ranked}


def make_skill_priority_receipt(request: SkillPriority, output: dict) -> dict:
    if not (len(output["prioritized"]) == len(request.qualified)):
        raise ValueError("skill_priority 结果无法与业务输入对账")
    return {
        "score_ceiling": max((a["priority"] for a in output["prioritized"]), default=0),
        "priority_leader": next((row["id"] for row in output["prioritized"]), None),
        "waiting_days_capped": [
            row["id"]
            for row in output["prioritized"]
            if row["wait"] > row["wait_credit"]
        ],
        "credit_by_apprentice": {
            p["id"]: p["wait_credit"] for p in output["prioritized"]
        },
        "highest_gap": max((row["gap"] for row in request.qualified), default=None),
        "oldest_application": max((x["wait"] for x in request.qualified), default=None),
        "counted_training_shops": len({x["shop"] for x in request.qualified}),
    }
