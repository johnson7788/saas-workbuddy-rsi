# saas-workbuddy-rsi

[![CI](https://github.com/johnson7788/saas-workbuddy-rsi/actions/workflows/ci.yml/badge.svg)](https://github.com/johnson7788/saas-workbuddy-rsi/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)

> 用 [FlashRSI](https://github.com/RUC-NLPIR/FlashRSI) 的 **Meta-Harness** 对
> [saas-workbuddy](https://github.com/johnson7788/saas-workbuddy) 的循证智能体做
> **递归自我改进（RSI）**：不改模型权重，只演化它的提示词与技能，用证据问答基准
> 度量改进是否真实。

## 这是什么

三样东西，装在一起就能复现：

| 组件 | 作用 |
| --- | --- |
| **WorkBuddy adapter** | FlashRSI 的 Target 适配器：每个任务开一个 headless pi 会话，把候选 Snapshot 的 `prompts/system.md` 与 `skills/evidence-qa/SKILL.md` 注入会话 |
| **med_ebm benchmark** | PubMedQA 证据问答基准：输出 `Answer: yes/no/maybe` + `Evidence: 摘要编号`，主指标 `ebm_score = 0.6×答案 + 0.4×引用有效` |
| **evidence app** | saas-workbuddy 应用目录里的「循证智能体」（UI 用；RSI 跑批不依赖它） |

## 架构

```
FlashRSI runner
└─ meta_harness 算法
   ├─ Target: WorkBuddy adapter ──headless pi 会话──> 模型端点（OpenAI 兼容）
   │     └─ 注入 Snapshot 的 prompts/system.md + skills/evidence-qa/SKILL.md
   ├─ Worker: MiniAgent（读历史 → 编辑 Snapshot 的提示词/技能）
   └─ Benchmark: med_ebm（两行协议打分：答案 + 引用编号）
```

三个接口点（详见 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)）：

| Meta-Harness 的要求 | 本仓库的对接方式 |
| --- | --- |
| Target 能执行「完整候选」 | 每个任务新开 pi 会话，`app_prompt` = 候选的 `prompts/system.md`，技能目录 = 候选的 `skills/` |
| 资源可版本化 | Snapshot 即文件树（prompt + skill），Worker 直接读写、diff、回滚 |
| 结果可打分 | 适配器把最终 assistant 文本转成 Trajectory，交 med_ebm 评分 |

## saas-workbuddy 需要改代码吗？

**RSI 跑批不需要。** 适配器直接调用 saas-workbuddy 的 Python 包
（`pi_coding_agent.bootstrap`）做 headless 会话，不依赖它的 Web 服务、不需要容器、
也不改动它的任何代码。

**只有一种情况需要加代码**：想让「循证智能体」出现在 saas-workbuddy 的 UI 应用列表里。
那是**纯新增**（`apps.py` 里加一个 `EVIDENCE = App(...)` 常量、在 `APPS` 元组里加一项，
外加一个技能文件），不改任何现有逻辑。`scripts/install_saas_app.py` 会自动完成，且幂等。

插件（`pubmed` / `clinical-calc`）是数据安装，不需要改代码。

## 快速开始

前置：Python 3.11+、[uv](https://docs.astral.sh/uv/)、一个 OpenAI 兼容的模型端点与 key。

```bash
# 1) FlashRSI（本仓库针对 commit 560f02d 验证）
git clone https://github.com/RUC-NLPIR/FlashRSI.git
cd FlashRSI && uv sync   # 或 python -m venv .venv && .venv/bin/pip install -e .

# 2) saas-workbuddy（针对 commit 165f374 验证）
git clone https://github.com/johnson7788/saas-workbuddy.git
cd saas-workbuddy && uv sync
cp .env.example .env      # 填 PI_API_KEY；MODEL=deepseek/deepseek-v4-flash

# 3) 安装适配器与基准（幂等；对目标 checkout 做最小注册）
python /path/to/saas-workbuddy-rsi/scripts/install_flashrsi.py /path/to/FlashRSI

# 4) 可选：把「循证智能体」应用装进 saas-workbuddy 的 UI 目录
python /path/to/saas-workbuddy-rsi/scripts/install_saas_app.py /path/to/saas-workbuddy

# 5) 模型地址覆盖（OpenAI 兼容端点），写入 ~/.pi/agent/models.json
#    providers.deepseek.baseUrl = https://your-endpoint/v1
```

数据已随仓库内置（`data/med_ebm/`，dev 500 / test 500，互斥），无需下载；
如需重新生成见 [`data/README.md`](data/README.md)。

运行测试（不需要 FlashRSI / saas-workbuddy，几秒完成）：

```bash
python -m pytest -q tests/
```

跑一次演化（路径按你的机器修改 `configs/med_ebm_workbuddy.yaml` 里的
`agent.workbuddy.python` 与 `models_json`；**在本仓库根目录运行**，让内置数据相对路径生效）：

```bash
cd /path/to/saas-workbuddy-rsi
/path/to/FlashRSI/.venv/bin/flashrsi run \
  --config configs/med_ebm_workbuddy.yaml \
  --algorithm meta_harness \
  --algorithm.worker.type agent --algorithm.worker.name miniagent \
  --algorithm.worker.max_turns 30 --algorithm.worker.timeout 900 \
  --algorithm.max_steps 1 \
  --set agent.llm.api_key="$KEY" \
  --set algorithm.worker.llm.api_key="$KEY" \
  --set algorithm.worker.llm.base_url="$ENDPOINT"
```

## 结果

### 小规模机制验证（WorkBuddy 目标，dev 3 / test 3）

| 阶段 | 结果 |
| --- | --- |
| seed dev | 0.8 |
| 候选 dev | **1.0（admit，improved_best=True）** |
| test | ebm_score 0.8（答案 0.667 / 引用 1.0） |
| Worker 改动 | 改写 `prompts/system.md`（五步协议）与 `skills/evidence-qa/SKILL.md`（句子角色/范围/强度） |

说明：3 题只证明适配链路与「Worker 能产出被采纳的改进」，**不构成统计结论**。

### 正式对比（FlashRSI med_ebm，200/200）

同一基准与算法在 FlashRSI 内的正式实验（目标 harness 为 MiniAgent，非 WorkBuddy）：

| 指标 | Seed | Best（演化后） | Δ |
| --- | ---: | ---: | ---: |
| test ebm_score | 0.814 | **0.850** | +0.036 |
| 答案正确率 | 0.690（138/200） | **0.750（150/200）** | **+12 题** |
| 引用有效性 | 1.000 | 1.000 | 0 |
| dev（搜索用） | 0.796 | 0.841 | +9 题 |

- 配对 2×2：同对 130 ｜ seed 独对 8 ｜ best 独对 20 ｜ 同错 42
- **McNemar 精确检验 p = 0.036（双侧，显著）**；ebm 配对符号检验 p = 0.036
- 结论：`med_ebm + Meta-Harness` 在 200 题规模下能产生统计显著的改进

> 该正式对比验证的是**基准与算法**；WorkBuddy 目标在 200/200 上的等价实验尚未运行
> （当前只有 3 题机制验证），是下一步工作。两个数字不可混用。

## 目录结构

```
adapter/agents/workbuddy/      FlashRSI Target 适配器（components.yaml + prompt + skill + runtime）
adapter/integrations/workbuddy.py  宿主侧执行绑定（免容器）
benchmark/med_ebm/             PubMedQA 证据问答基准（评分器）
saas_workbuddy/                evidence App 定义 + 技能
scripts/install_flashrsi.py    把适配器/基准注册进 FlashRSI（幂等）
scripts/install_saas_app.py    把 evidence App 装进 saas-workbuddy（幂等）
configs/                       可直接运行的实验配置（默认 limit=6 冒烟；正式用 limit=400）
data/                          内置 med_ebm 数据（dev 500 / test 500，互斥）
docs/                          架构与复现说明
tests/                         安装脚本的离线测试
```

## 设计要点

- **库级集成，而不是服务级**：适配器用 saas-workbuddy 的 pi 包直接起会话，免容器、
  免 Web 服务，跑批与 UI 互不影响。
- **演化范围 = Snapshot 声明的资源**（`components.yaml` 的 prompt + skill）。
  `apps.py` 不在演化范围——让算法改代码的风险远大于改提示词/技能。
- **每任务新会话**：单机模式原生共享会话，适配器强制每个任务独立会话，避免上下文串扰。
- **Worker 超时要给足**：MiniAgent 读历史 + 编辑通常需要数分钟，建议 ≥900s。

## 限制

- 目标运行在宿主侧（依赖 saas-workbuddy 的 venv），不经过 FlashRSI 的容器隔离；
- 引用有效性只校验「编号存在于本题材料」，不校验「引文是否真的支持结论」；
- 小样本结果不具统计效力，正式结论请用 200+ 题配对检验（`--set benchmark.limit=400` 即 dev 200 / test 200）。

## License

Apache-2.0（本仓库）。依赖的 FlashRSI 为 Apache-2.0，saas-workbuddy 为 MIT；
各自遵循其上游许可。

## 致谢

- [RUC-NLPIR/FlashRSI](https://github.com/RUC-NLPIR/FlashRSI) — Snapshot、Meta-Harness 与评测框架
- [johnson7788/saas-workbuddy](https://github.com/johnson7788/saas-workbuddy) — 可嵌入的 Python agent 框架
- [qiaojin/PubMedQA](https://github.com/qiaojin/PubMedQA) — 证据问答数据
