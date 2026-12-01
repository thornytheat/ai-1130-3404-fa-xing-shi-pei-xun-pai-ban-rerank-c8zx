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
