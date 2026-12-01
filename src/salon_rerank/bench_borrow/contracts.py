from collections.abc import Mapping
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)

from typing_extensions import TypedDict


POLICY = (
    "在排班入口为同期争用工位的两班签发借台单：只借证照有效且台种匹配的候补学徒，"
    "借出后撑不起原班最低开课人数的借台整单拒绝，原单换版则签发失败并各自保留原版工位与名单。"
)
STAGE = "bench_borrow"


class ScheduledValueItem(TypedDict):
    id: StrictStr
    shop: StrictStr
    station: StrictStr
    priority: StrictInt


class QueuedValueItem(TypedDict):
    id: StrictStr
    shop: StrictStr
    station: StrictStr
    priority: StrictInt
    reason: StrictStr


class QualifiedValueItem(TypedDict):
    id: StrictStr
    expires: StrictInt
    station: StrictStr


class CapacityRowValueItem(TypedDict):
    station: StrictStr
    seats: StrictInt


class ShiftDocument(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    shift_id: StrictStr
    day: StrictInt
    minimum: StrictInt
    capacity_rows: list[CapacityRowValueItem]
    scheduled: list[ScheduledValueItem]
    queued: list[QueuedValueItem]
    qualified: list[QualifiedValueItem]

    @model_validator(mode="after")
    def check_document(self) -> Self:
        if not self.shift_id.strip():
            raise ValueError("班次必须带班次编号")
        if self.day < 0:
            raise ValueError("培训日序不得为负")
        if self.minimum < 1:
            raise ValueError("开班人数门槛须大于零")
        if not self.capacity_rows:
            raise ValueError("班次必须登记工位容量")
        if any(row["seats"] < 0 for row in self.capacity_rows):
            raise ValueError("工位容量须为非负整数")
        if len({row["station"] for row in self.capacity_rows}) != len(
            self.capacity_rows
        ):
            raise ValueError("同一班次的工位不得重复登记")
        if any(not row["station"].strip() for row in self.capacity_rows):
            raise ValueError("工位种类不可为空")
        roster = self.scheduled + self.queued
        if any(not person["id"].strip() for person in roster):
            raise ValueError("学徒编号不可为空")
        if any(not person["shop"].strip() for person in roster):
            raise ValueError("学徒必须归属门店")
        if any(not person["station"].strip() for person in roster):
            raise ValueError("学徒必须登记所需工位种类")
        if any(person["priority"] < 0 for person in roster):
            raise ValueError("排位优先值不能为负")
        ids = [person["id"] for person in roster]
        if len(set(ids)) != len(ids):
            raise ValueError("同一班次内学徒不可重复出现")
        if any(person["expires"] < 0 for person in self.qualified):
            raise ValueError("证照有效日期不得为负")
        qualified_ids = [person["id"] for person in self.qualified]
        if len(set(qualified_ids)) != len(qualified_ids):
            raise ValueError("同一班次内证照名册不可重复")
        seated = {row["station"] for row in self.capacity_rows if row["seats"] > 0}
        if any(person["station"] not in seated for person in self.scheduled):
            raise ValueError("已落位学徒的工位必须在本班容量登记内")
        occupied: dict[str, int] = {}
        for person in self.scheduled:
            occupied[person["station"]] = occupied.get(person["station"], 0) + 1
        for row in self.capacity_rows:
            if occupied.get(row["station"], 0) > row["seats"]:
                raise ValueError("正式名单不得超过本班工位容量")
        return self


class BenchBorrowRequest(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    lender: ShiftDocument
    borrower: ShiftDocument
    baseline_versions: dict[str, StrictStr] = Field(min_length=2, max_length=2)

    @model_validator(mode="after")
    def check_pair(self) -> Self:
        lender, borrower = self.lender, self.borrower
        if lender.shift_id == borrower.shift_id:
            raise ValueError("借台双方必须是两个不同班次")
        shifts = {lender.shift_id, borrower.shift_id}
        if set(self.baseline_versions) != shifts:
            raise ValueError("原单版本必须分别对应借台两班")
        if any(
            len(digest_value) != 64
            or any(ch not in "0123456789abcdef" for ch in digest_value)
            for digest_value in self.baseline_versions.values()
        ):
            raise ValueError("原单版本须为 64 位小写十六进制摘要")
        if {row["station"] for row in lender.capacity_rows} & {
            row["station"] for row in borrower.capacity_rows
        }:
            raise ValueError("争用工位的两班不可登记同一种实操台")
        lender_ids = {p["id"] for p in lender.scheduled + lender.queued}
        borrower_ids = {p["id"] for p in borrower.scheduled + borrower.queued}
        if lender_ids & borrower_ids:
            raise ValueError("同一学徒不可同时出现在两班名单中")
        for shift in (lender, borrower):
            known = {p["id"] for p in shift.scheduled + shift.queued}
            if unknown := {p["id"] for p in shift.qualified} - known:
                raise ValueError(
                    f"班次 {shift.shift_id} 的证照名册出现未登记学徒："
                    + ",".join(sorted(unknown))
                )
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        super().__init__(STAGE + " 输入无效")
        self.stage, self.fields = STAGE, fields


def decode(values: Mapping) -> BenchBorrowRequest:
    try:
        return BenchBorrowRequest.model_validate(values)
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
    model = BenchBorrowRequest.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
