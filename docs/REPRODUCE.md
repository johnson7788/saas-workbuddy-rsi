# 复现步骤

以下命令以 macOS/Linux 为例；`FLASHSI`、`WB`、`RSI` 分别指三个仓库路径。

## 0. 前置

- Python 3.11+（FlashRSI 推荐 3.12）
- [uv](https://docs.astral.sh/uv/)
- 一个 OpenAI 兼容的模型端点与 key（示例用 LiteLLM 网关 + deepseek-v4-flash）

## 1. 安装 FlashRSI（固定 commit）

```bash
git clone https://github.com/RUC-NLPIR/FlashRSI.git "$FLASHSI"
cd "$FLASHSI" && git checkout 560f02dfaa415be808647ae4c70d149423879cba
uv venv --python 3.12 && uv sync      # 或 python -m venv .venv && .venv/bin/pip install -e .
```

## 2. 安装 saas-workbuddy（固定 commit）

```bash
git clone https://github.com/johnson7788/saas-workbuddy.git "$WB"
cd "$WB" && git checkout 165f3740ad7b91244b39b2cf0a84e82f78389e92
uv sync
```

配置模型地址（OpenAI 兼容端点），写入 `~/.pi/agent/models.json`：

```jsonc
{
  "providers": {
    "deepseek": {
      "baseUrl": "https://your-endpoint/v1",
      "models": [{ "id": "deepseek-v4-flash", "reasoning": true }]
    }
  }
}
```

## 3. 安装适配器与基准

```bash
python "$RSI/scripts/install_flashrsi.py" "$FLASHSI"
```

脚本会复制适配器、benchmark，并对 4 个文件做最小注册（幂等）。
重复执行不会产生额外改动；锚点不匹配时会明确报错（说明 FlashRSI 版本不同）。

## 4. 数据

数据已随本仓库内置在 `data/med_ebm/`（dev 500 / test 500，互斥），**无需下载**。

如需重新生成（可选）：

```bash
# 走 HF 镜像
HF_ENDPOINT=https://hf-mirror.com python "$RSI/scripts/fetch_med_ebm_data.py"
# 或已有 parquet 时离线转换
python "$RSI/scripts/fetch_med_ebm_data.py" --parquet /path/to/pqa_labeled.parquet
```

注意：脚本默认写到当前目录的 `examples/data/med_ebm/`，可用 `--out-dir` 指定；
重新生成后请确认与 `data/README.md` 里的 sha256 一致。

## 5. 可选：把应用装进 saas-workbuddy 的 UI

```bash
python "$RSI/scripts/install_saas_app.py" "$WB"
```

纯新增：`apps.py` 里加 `EVIDENCE` 常量与 `APPS` 一项，并把技能复制到
`~/.pi/agent/skills/evidence-qa/SKILL.md`。重启 `./start.sh` 后在应用列表里可见。

## 6. 跑演化

先修改 `configs/med_ebm_workbuddy.yaml` 中：

- `agent.workbuddy.python` → `$WB/.venv/bin/python`
- `agent.workbuddy.models_json` → `~/.pi/agent/models.json`

```bash
cd "$FLASHSI"
.venv/bin/flashrsi run \
  --config "$RSI/configs/med_ebm_workbuddy.yaml" \
  --algorithm meta_harness \
  --algorithm.worker.type agent --algorithm.worker.name miniagent \
  --algorithm.worker.max_turns 30 --algorithm.worker.timeout 900 \
  --algorithm.max_steps 1 \
  --set agent.llm.api_key="$KEY" \
  --set algorithm.worker.llm.api_key="$KEY" \
  --set algorithm.worker.llm.base_url="$ENDPOINT"
```

先跑 `--check-only` 确认启动，再正式跑。

## 7. 结果检查

```bash
ls runs/                          # 最新 run 目录
cat runs/<run-id>/result.json     # 选中 Snapshot 与 test 指标
cat runs/<run-id>/trajectories/*-decision.json   # admit/decline/promote
```

## 常见问题

| 现象 | 处理 |
| --- | --- |
| `agent.workbuddy.python` 报错 | 指向 saas-workbuddy 的 `.venv/bin/python`，不是系统 Python |
| Worker 超时 | `--algorithm.worker.timeout 900`；miniagent 读历史较慢 |
| 模型 401 | 确认 `~/.pi/agent/models.json` 的 baseUrl 与 key 匹配同一端点 |
| 分数全 0 | 看 test 轨迹的 `output` 是否包含两行协议；检查模型是否输出了别的格式 |
| `install_flashrsi.py` 报 anchor 不匹配 | FlashRSI 版本不同；对齐 README 中的 commit，或按脚本里的 anchor 手工修改 |
