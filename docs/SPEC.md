# 发型师培训排班重排 · 业务规格

先核验证照，再按等待与训练适配评分，最后编排工位并限制同店集中率。

区域培训主管使用 `result.decision` 处理门店学徒实操培训申请。最终交付为按带教工位容量落位的实操序列。

有效请求的业务拒绝在结果体保留原因与交接动作。格式错误返回 422。输入时间使用样例所列业务日序或相对分钟，窗口结束点采用各阶段声明的比较方式。运行凭证按规范化 UTF-8 JSON 计算摘要，可用 `verify` 核对。

## 决策阶段

### apprentice_scope

实操培训按培训当日核验资格；过期申请进入证照补件队列。

输入字段 `applications`、`day`。
  
对账字段 `qualified.0.id`、`expired`。

### skill_priority

以等待日数和实操能力缺口评分，同分先保证等待时长。

输入字段 `qualified`。
  
对账字段 `prioritized.0.id`、`prioritized.0.priority`、`prioritized.2.id`。

### station_capacity

对齐所需实操台种类与容量，隔离未开设技能的申请。

输入字段 `prioritized`、`stations`。
  
对账字段 `schedule_pool.0.id`、`capacity_rows.0.seats`、`no_station`。

### shop_diversity

依分数落位，同时约束工位和门店占比，余下申请进入候补。

输入字段 `schedule_pool`、`capacity_rows`、`per_shop`。
  
对账字段 `scheduled.0.id`、`scheduled.1.id`、`queued.0.id`、`unused_seats`。

### training_roster

确认最低开班人数，签发分工位签到序列并单列证照补件。

输入字段 `scheduled`、`queued`、`expired`、`no_station`、`minimum`。
  
对账字段 `decision`、`handoff.roster_by_station.cut`、`handoff.carry_forward`。

## 跨班借台（bench_borrow）

在排班入口为同期争用工位的两班签发一张借台单，写清两班落位结果。该操作独立于主流程，输入为两班各自的原单快照（`lender`、`borrower`）与 `baseline_versions`，不改变主流程五阶段。

- **只认证照与台种**：借来的台只算培训当日证照仍有效（`expires >= day`）、且该台能练候补学徒对应项目（台种在借出班容量登记内）的人；证照过期记 `credential-invalid`，台种不开设记 `skill-mismatch`，同台种席位借完记 `no-borrowed-seat`。
- **候补按分落位**：借台方候补按 `priority` 降序、同分按编号取用，借出台在借台单标注 `bench_origin` 为借出班；落位结果分两班列出，未到课者留在借台方候补并附原因。
- **容量红线**：借出后必须仍能撑起借出班原单的最低开课人数（先占满正式名单，再保留开班余量）；可借席位不足时整笔借台拒绝（`lender-capacity-exceeded`），两班各自保留原版工位和名单，不做部分借出。
- **调台成本**：交接动作只通知实际有学徒调台的门店（`handoff.notify_shops` 去重），并报告调台工位数 `changed_stations` 与借出席位数 `borrowed_seats`，供主管在多借台多通知之间权衡。
- **换版失效**：任一班原单的当前摘要与 `baseline_versions` 不一致即 `version-conflict`，借台单签发失败，两班各自保留原版工位和名单；版本冲突是业务结果（200），契约格式错误才返回 422。

无候补需求（`no-borrow-demand`）或候补全部不满足证照/台种条件（`no-eligible-waiter`）同样拒单并保留原版。

接口：`POST /api/bench-borrow` 返回借台单；`POST /api/bench_borrow/inspect` 与 `GET /api/bench_borrow/schema` 沿用阶段契约；CLI 为 `borrow-bench`（`--input` 支持文件与 `-` 标准输入，缺省读样例）。

