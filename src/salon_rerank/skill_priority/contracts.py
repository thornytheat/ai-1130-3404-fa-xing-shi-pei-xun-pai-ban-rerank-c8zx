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


POLICY = "以等待日数和实操能力缺口评分，同分先保证等待时长。"
STAGE = "skill_priority"


class QualifiedValueItem(TypedDict):
    expires: StrictInt
    gap: StrictInt
    id: StrictStr
    shop: StrictStr
    station: StrictStr
    wait: StrictInt


class SkillPriority(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    qualified: list[QualifiedValueItem]

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (all(a["wait"] >= 0 and 0 <= a["gap"] <= 5 for a in self.qualified)):
            raise ValueError("等待期或能力缺口超范围")
        if not (len({p["id"] for p in self.qualified}) == len(self.qualified)):
            raise ValueError("每位学徒只进入一次评分")
        if not (all(person["shop"].strip() for person in self.qualified)):
            raise ValueError("技能评分须能定位到学徒所属门店")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> SkillPriority:
    try:
        return SkillPriority.model_validate(values)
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
    model = SkillPriority.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
