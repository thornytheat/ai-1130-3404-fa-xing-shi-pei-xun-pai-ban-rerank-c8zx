from collections.abc import Mapping
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    JsonValue,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)


from typing_extensions import TypedDict


POLICY = "确认最低开班人数，签发分工位签到序列并单列证照补件。"
STAGE = "training_roster"


class ScheduledValueItem(TypedDict):
    id: StrictStr
    priority: StrictInt
    shop: StrictStr
    station: StrictStr


class QueuedValueItem(TypedDict):
    id: StrictStr
    reason: StrictStr


class ExpiredValueItem(TypedDict):
    expired_by: StrictInt
    id: StrictStr


class TrainingRoster(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    scheduled: list[ScheduledValueItem]
    queued: list[QueuedValueItem]
    expired: list[ExpiredValueItem]
    no_station: list[JsonValue]
    minimum: StrictInt

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (self.minimum >= 1):
            raise ValueError("开班人数门槛须大于零")
        if not (
            not ({x["id"] for x in self.scheduled} & {x["id"] for x in self.queued})
        ):
            raise ValueError("正式学徒和候补学徒不能交叉")
        if not (len({r["id"] for r in self.scheduled}) == len(self.scheduled)):
            raise ValueError("签到名单不可出现重复学徒")
        if not (
            not ({r["id"] for r in self.expired} & {r["id"] for r in self.scheduled})
        ):
            raise ValueError("证照待续的学徒不可签发签到单")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> TrainingRoster:
    try:
        return TrainingRoster.model_validate(values)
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
    model = TrainingRoster.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
