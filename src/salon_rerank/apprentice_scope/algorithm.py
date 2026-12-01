from .contracts import ApprenticeScope


def calculate(request: ApprenticeScope) -> dict:
    applications = request.applications
    day = request.day
    valid, expired = [], []
    for person in sorted(applications, key=lambda a: a["id"]):
        if person["expires"] >= day:
            valid.append(person)
        else:
            expired.append({"id": person["id"], "expired_by": day - person["expires"]})
    return {"qualified": valid, "expired": expired}


def make_apprentice_scope_receipt(request: ApprenticeScope, output: dict) -> dict:
    if not (
        len(output["qualified"]) + len(output["expired"]) == len(request.applications)
    ):
        raise ValueError("apprentice_scope 结果无法与业务输入对账")
    return {
        "valid": len(output["qualified"]),
        "training_day": request.day,
        "credential_renewal_count": len(output["expired"]),
        "qualified_shops": sorted({row["shop"] for row in output["qualified"]}),
        "credential_expires_today": [
            r["id"] for r in output["qualified"] if r["expires"] == request.day
        ],
        "waiting_days_in_renewal": sum(row["expired_by"] for row in output["expired"]),
        "qualifying_skills": sorted({row["station"] for row in output["qualified"]}),
    }
