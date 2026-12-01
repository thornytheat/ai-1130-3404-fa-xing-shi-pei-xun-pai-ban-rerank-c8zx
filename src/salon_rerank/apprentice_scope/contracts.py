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


POLICY = "实操培训按培训当日核验资格；过期申请进入证照补件队列。"
STAGE = "apprentice_scope"


class ApplicationsValueItem(TypedDict):
    expires: StrictInt
    gap: StrictInt
    id: StrictStr
    shop: StrictStr
    station: StrictStr
    wait: StrictInt


class ApprenticeScope(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    applications: list[ApplicationsValueItem]
    day: StrictInt

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not (
            self.day >= 0
            and len({a["id"] for a in self.applications}) == len(self.applications)
        ):
            raise ValueError("日期非负且申请人唯一")
        if not (
            all(a["shop"].strip() and a["station"].strip() for a in self.applications)
        ):
            raise ValueError("培训申请必须分属门店和工位")
        if not (all(a["expires"] >= 0 for a in self.applications)):
            raise ValueError("证照有效日期不得为负")
        if not (all(bool(row["id"].strip()) for row in self.applications)):
            raise ValueError("培训申请必须带学徒编号")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> ApprenticeScope:
    try:
        return ApprenticeScope.model_validate(values)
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
    model = ApprenticeScope.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
