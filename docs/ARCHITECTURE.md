# 架构说明

## 执行链路

```
flashrsi run --config ... --algorithm meta_harness
        │
        ▼
FlashRSI runner
  ├─ 装配 benchmark（med_ebm）与 agent（workbuddy）
  ├─ runner 绑定：config.agent.name == "workbuddy"
  │     └─ flashrsi/integrations/workbuddy.py → target._env_runner = _solve
  ├─ meta_harness
  │     ├─ seed 在 dev 上评测
  │     ├─ Worker（MiniAgent）读历史、编辑候选 Snapshot（prompts/ + skills/）
  │     ├─ 候选在 dev 上评测；严格提升才更新 best
  │     └─ promote → test 单评
  └─ 证据写入 runs/<run-id>/{config.yaml,snapshots/,trajectories/,result.json}
```

每个任务的实际执行：

```
_solve(agent, task)
  └─ agent.run(task.question)                     # 走 WorkBuddy._run
       ├─ 读取 files_dir（候选 Snapshot 导出）
       │    ├─ prompts/system.md     → --app-prompt
       │    └─ skills/**             → 复制进临时 agent_dir/skills
       ├─ 用 saas-workbuddy venv 的 python 运行 runtime/run_session.py
       │    ├─ BootstrapOptions(cwd=临时目录, agent_dir=临时目录,
       │    │     app_prompt=快照提示词, app_skills=("evidence-qa",),
       │    │     model_pattern=..., api_key=环境变量)
       │    ├─ bootstrap() → AgentSession（pi 的 headless 会话）
       │    ├─ session.prompt(任务文本) → wait_for_idle()
       │    └─ 取最后一条 assistant 文本 + usage → JSON
       └─ JSON → Trajectory(output, usage) → 交给 med_ebm 评分
```

## 为什么是「库级」集成而不是「服务级」

FlashRSI 的 `supplied_context` 执行器把 Target 放进 Docker 容器，模型流量走白名单。
这对原生 Python harness（MiniAgent）合适，但 saas-workbuddy 的宿主是它自己的虚拟环境
（`pi_coding_agent`、`pi_agent` 及其依赖都在那里）。把整套 pi 依赖搬进 FlashRSI 的容器
既慢又脆弱，因此适配器选择：

- **在宿主上**用 saas-workbuddy 的 venv 起 headless 会话；
- 不依赖 saas-workbuddy 的 Web 服务（无需 8787 端口、无需登录态）；
- 每个任务独立进程 + 独立临时 agent_dir，天然隔离。

代价是失去容器级隔离；对「离线评测 + 本地复现」场景可以接受，且 benchmark 任务本身
不执行不可信代码。

## Snapshot 里演化什么

`adapter/agents/workbuddy/components.yaml`：

```yaml
prompt:
  - prompts/**
skill:
  - skills/**
```

因此 Worker 能编辑 `prompts/system.md` 与 `skills/evidence-qa/SKILL.md`，其余文件
（适配器代码、runtime、配置）不在演化范围。这是刻意的边界：提示词/技能是数据，
改动风险低、可审查；代码改动需要人审。

## 注册点（安装脚本做的事）

| 文件 | 改动 |
| --- | --- |
| `flashrsi/agents/__init__.py` | 导出 `WorkBuddy` |
| `flashrsi/benchmarks/__init__.py` | 导出 `MedEBM` |
| `flashrsi/runner.py` | `_AGENTS` / `_BENCHMARKS` 注册；`workbuddy` 走宿主侧绑定 |
| `flashrsi/_startup.py` | `med_ebm` 加入 supplied-context 分类；`workbuddy` 跳过 Docker 预检 |

全部为**纯新增或条件分支**，不改原有 harness 的行为。

## 评分协议

任务文本自带 `Answer:` / `Evidence:` 协议；`med_ebm._score` 从输出末尾解析：

- `answer_accuracy`：最终 `Answer:` 行与标注是否一致；
- `citation_valid`：`Evidence:` 行至少一个编号，且所有编号都存在于本题摘要；
- `ebm_score = 0.6 × answer + 0.4 × citation`。

失败任务计 0 分（分母恒为题目总数）。解析确定性、逐题可复核。

## 与交互式 UI 的关系

- UI 会话使用 `apps.py` 里的「循证智能体」提示词 + `~/.pi/agent/skills` 下的技能；
- RSI 跑批使用 Snapshot 里的提示词 + 技能；
- 两者刻意分离：演化不会改动线上应用的提示词，部署时再决定是否把演化结果同步过去。
