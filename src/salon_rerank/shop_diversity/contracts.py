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


POLICY = "依分数落位，同时约束工位和门店占比，余下申请进入候补。"
STAGE = "shop_diversity"


class SchedulePoolValueItem(TypedDict):
    expires: StrictInt
    gap: StrictInt
    id: StrictStr
    priority: StrictInt
    shop: StrictStr
    station: StrictStr
    wait: StrictInt
    wait_credit: StrictInt


class CapacityRowsValueItem(TypedDict):
    seats: StrictInt
    station: StrictStr


class ShopDiversity(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    schedule_pool: list[SchedulePoolValueItem]
    capacity_rows: list[CapacityRowsValueItem]
    per_shop: StrictInt

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (self.per_shop > 0):
            raise ValueError("门店至少允许一个实操席")
        if not (
            len({row["station"] for row in self.capacity_rows})
            == len(self.capacity_rows)
        ):
            raise ValueError("容量登记不允许重复工位")
        if not (all(row["seats"] >= 0 for row in self.capacity_rows)):
            raise ValueError("实操站点容量须为非负整数")
        if not (len({r["id"] for r in self.schedule_pool}) == len(self.schedule_pool)):
            raise ValueError("门店约束重排的申请池应先去重")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> ShopDiversity:
    try:
        return ShopDiversity.model_validate(values)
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
    model = ShopDiversity.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
