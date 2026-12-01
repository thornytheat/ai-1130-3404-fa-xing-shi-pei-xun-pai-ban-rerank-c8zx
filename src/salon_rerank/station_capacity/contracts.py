from collections.abc import Mapping
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)


from typing_extensions import TypedDict


POLICY = "对齐所需实操台种类与容量，隔离未开设技能的申请。"
STAGE = "station_capacity"


class PrioritizedValueItem(TypedDict):
    expires: StrictInt
    gap: StrictInt
    id: StrictStr
    priority: StrictInt
    shop: StrictStr
    station: StrictStr
    wait: StrictInt
    wait_credit: StrictInt


class StationsValueItem(TypedDict):
    kind: StrictStr
    seats: StrictInt


class StationCapacity(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    prioritized: list[PrioritizedValueItem]
    stations: list[StationsValueItem]

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (
            all(s["seats"] >= 0 for s in self.stations)
            and len({s["kind"] for s in self.stations}) == len(self.stations)
        ):
            raise ValueError("工位不得重复或为负数")
        if not (all(a["priority"] >= 0 for a in self.prioritized)):
            raise ValueError("排位优先值不能为负")
        if not (all(s["kind"].strip() for s in self.stations)):
            raise ValueError("实操台种类不可为空")
        if not (len({a["id"] for a in self.prioritized}) == len(self.prioritized)):
            raise ValueError("工位排班不可对同一学徒重复配位")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> StationCapacity:
    try:
        return StationCapacity.model_validate(values)
    except ValidationError as error:
        issues = [
            dict(
                field=".".join(map(str, item["loc"])) or "business_data",
                kind=item["type"],
            )
            for item in error.errors(
                include_input=False, include_context=False, include_url=False
            )
        ]
        for item, issue in zip(error.errors(include_input=False), issues, strict=True):
            if not item["loc"]:
                issue["detail"] = item["msg"]
        raise StageInputError(issues) from error


def inventory() -> dict:
    model = StationCapacity.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
