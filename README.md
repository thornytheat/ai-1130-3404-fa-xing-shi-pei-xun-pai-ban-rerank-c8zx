> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 发型师培训排班重排

区域培训主管用它处理门店学徒实操培训申请，取得按带教工位容量落位的实操序列。先核验证照，再按等待与训练适配评分，最后编排工位并限制同店集中率。

## 启动与演示

```bash
docker compose up -d --build --wait
docker compose exec -T app python -m salon_rerank.cli allocate-workbenches --summary
docker compose exec -T app python -m salon_rerank.cli allocate-workbenches --case exception --summary
docker compose exec -T app python -m salon_rerank.cli borrow-bench --case regular
docker compose exec -T app python -m salon_rerank.cli inspect apprentice_scope
docker compose exec -T app pytest -q
```

- 接口文档 `http://127.0.0.1:18283/docs`


调用 `/api/scenarios/regular` 或 `/api/scenarios/exception` 取业务单据，将其中的 `values` 原样 POST 到 `/api/run`。单独执行阶段时，可在接口文档里查看阶段契约。

CLI 的 `--input` 支持 JSON 文件与标准输入 `-`。`--stop-at` 可以在任一阶段停算。可将完整输出保存到文件，再执行 `verify <决策单路径> --input <原单据路径>` 核对。

运行 `compare <原单据路径> <修订单据路径>` 可以得到变更阶段和业务交接动作。HTTP 可将两份单据作为 `original` 和 `amendment` 提交给 `/api/compare`。

[业务规格](docs/SPEC.md)
