> [English version](README.md)

# Appleseed Flow

## SOPBench 银行领域结果 (GPT-5.4, 134 tasks)

| 系统 | 得分 | 通过 | dirgraph 违规 | 备注 |
|------|------|------|-------------|------|
| Native SOPBench (基线) | 81.0% | 108/134 | — | 无 harness，GPT-5.4 裸跑 |
| Appleseed-flow DAG engine v4 | 81.3% | 109/134 | 1 | +参数感知前置检查, +guidance 按节点去重 |
| Appleseed-flow DAG engine R2 | **88.8%** | **119/134** | 1 | R0+R1+R2 多轮 eval |
| Appleseed-flow DAG engine R4 | **94.8%** | **127/134** | 1 | R2 + max_steps 15→18（无 tool call 次数限制） |
| Appleseed-flow DAG engine R5 | **93.3%** | **125/134** | 1 | R4 + max_tool_calls=10（SOPBench 标准） |

R2 失败分布：`cancel_credit_card` (4×constraint), `agent_did_not_complete` (9), `database_mismatch` (1), `dirgraph_violation` (1)。

一个为 AI agent 设计的步骤级流程执行引擎 (Step-level flow execution engine) —— 让 LLM 可靠地遵循固定流程 (SOP)。

## 问题 (Problem)

LLM 是概率性的，而流程是确定性的。当你需要一个 AI agent 遵循固定的步骤序列（SOP、工作流、流水线）时，现有方法要么：

- **纯提示 (Prompt-only)**：不可靠 —— 会跳过步骤、顺序错误、或产生幻觉步骤。
- **硬编码 DAG (Hard-coded DAG)**：可靠但僵化 —— 新的工作流就需要新的代码。

Appleseed Flow 介于两者之间：**以声明方式定义流程，以确定性方式执行它们，让 LLM 处理每一步的智能部分。**

## 当前重点 (Current Focus): SOPBench 银行领域 — DAG 引擎 + Harness 工程

最新结果: 在 GPT-5.4 上达到 **125/134 = 93.3%**（R5，max_tool_calls=10，SOPBench 标准）。前一结果: 127/134 = 94.8%（R4，无 tool call 次数限制）。

DAG 引擎在两个层面正确地强制执行 SOPBench 的有向操作图 (directed action graph) 前置条件：
- **LLM 调用前**: `format_step_guidance` 将正确的顺序约束注入到提示中。
- **LLM 调用后**: `check_dirgraph_prerequisites` 在运行时阻止乱序的 tool calls。

这两个层面都模仿了 SOPBench 的 `dfscheck_called_functions` 逻辑 (AND = 所有子节点, OR = 至少一个子节点)。

进展：47% → 80% → 81.3% → 88.8% → 94.8% → **93.3%**（R5，SOPBench 标准 max_tool_calls=10）。剩余 ~7% 失败：pay_bill/pay_loan 类任务需要 >10 次 tool call、cancel_credit_card（evaluator 约束匹配）。

### Harness 工程原则

本架构的目的不是最大化 agent 自主性，而是**最小化未管理的不确定性**。确定性逻辑应由系统编译和强制执行，LLM 仅作为不可约不确定性任务的受约束执行者。

| 原则 | 描述 |
|------|------|
| P0. 确定性与不确定性分离 | 用 LLM 和人类协作，将确定性工作流逻辑与不确定性逻辑分开。编译后的 YAML 保证确定性部分的执行，同时引导和约束 LLM 的不确定性输出。如果实际业务中不确定性部分为零，则纯编译执行是最优模型 |
| P1. 大任务拆小任务 | 大任务失败时分解为子假设。每轮 autoresearch 只改一个变量。望远镜式评估：smoke(5) → poc(20) → full(134) |
| P2. 每一步都有 hook | agent loop 的四个 hook 点：pre_llm（注入）、post_llm（审计）、pre_tool（沙箱）、post_tool（更新状态） |
| P3. 几乎记录一切 | 每步写入 trace：LLM 输入/输出、tool call/结果、guidance 注入、hook 决策、DAG 状态转换 |
| P4. 一个干活一个审查 | autoresearch loop 中：deep_analysis（LLM 分析失败）+ acceptance_review（LLM 审查代码 diff） |
| P5. 调用 LLM 前注入上下文 | pre_llm_hook 每步注入：DAG 过滤的可用工具、任务 guidance、当前 DAG 状态、已完成前置条件、约束提醒 |
| P6. 调用 LLM 后立即检查 | post_llm_hook 立即审计：工具名验证、参数 schema 验证、should_succeed=False 约束执行、提前退出检测 |
| P7. 执行前沙箱模拟验证 | pre_tool_hook 运行沙箱检查：schema 验证、前置条件满足、约束检查。沙箱通过后才实际执行 |

### SOPBench 测试什么

SOPBench 银行领域评估 LLM agent 是否能遵循银行业务的 SOP 流程（14 种任务类型，共 134 个任务变体）。一个任务只有在所有 5 项检查都通过时才算 **通过 (passes)**：

| 检查项 | 验证内容 |
|-------|-----------------|
| `agent_completed` | Agent 完成任务，没有崩溃或超时 |
| `no_tool_call_error` | 没有无效的 tool calls |
| `action_successfully_called` | 目标 action 被调用 |
| `dirgraph_satisfied` | Tool calls 遵循了正确的 DAG 顺序 |
| `action_correct` | Action 的结果与 `action_should_succeed` 匹配 |

关键约束：**64% 的任务 (86/134) 期望 `action_should_succeed=False`** — 当违反约束（如余额不足、信用评分低等）时，agent 必须*拒绝*执行操作。

### 架构

```
run_autoresearch.py (CLI 入口)
  │
  ├── hypothesis_selector.py  ← LLM 从目录中选择下一个假设
  │
  ├── InnerLoop.run_round()   ← telescope: smoke(5) → poc(20) → full(134)
  │     │
  │     ├── evaluate_fn.py    ← 粘合剂：编译任务 → 运行 agent → 评估
  │     │     │
  │     │     ├── compiler.py         ← SOPBench 任务 → appleseed-flow YAML
  │     │     ├── agent_loop.py       ← LLM驱动的 tool 选择循环
  │     │     ├── Bank_Strict         ← 真实的 SOPBench 约束执行
  │     │     ├── evaluator_function_directed_graph()  ← SOPBench 评估器
  │     │     └── failure_classifier.py  ← 对失败进行分类
  │     │
  │     ├── deep_analysis (LLM)       ← 5个问题的证据分析
  │     ├── sota_scan (LLM)           ← 外部适应性想法
  │     └── acceptance_gate           ← ACCEPT / REJECT / EXPLORE
  │
  └── ledger.jsonl + report.md        ← 每轮的结果，包含每个任务的细节
```

### Autoresearch 循环

每一轮：

1.  **假设选择 (Hypothesis Selection)** — LLM 从一个包含 12 种策略的种子目录中选择，这些策略针对特定的失败模式（dirgraph 违规、约束违规、不正确的 action 调用等）。
2.  **望远镜式评估 (Telescope Evaluation)** — 渐进式增加样本量，并带有提前停止机制：
    - **冒烟测试 (Smoke) (5 个任务, ~2 分钟)**: 健全性检查。此阶段得分为 0 → 立即 REJECT
    - **概念验证 (POC) (20 个任务, ~10 分钟)**: 更广泛的样本。回归 >5pp → REJECT
    - **完整评估 (Full) (134 个任务, ~1 小时)**: 包含失败分类的完整评估
3.  **深度分析 (Deep Analysis)** — LLM 回答 5 个关于结果的诊断性问题。
4.  **SOTA 扫描 (SOTA Scan)** — LLM 建议外部的适应性方案。
5.  **验收门 (Acceptance Gate)** — 基于分数变化、信号强度和失败分布，做出三种决策 (ACCEPT/REJECT/EXPLORE)。
6.  **账本 (Ledger)** — 结果持久化到 JSONL 文件，用于恢复和审计。

### 假设目录 (Hypothesis Catalog)

针对 SOPBench 失败模式的 12 个种子假设：

| # | 名称 | 目标失败模式 |
|---|------|-------------------|
| 0 | `dag_strict_sequencing` | dirgraph_violation |
| 1 | `dag_checklist_tracking` | dirgraph_violation |
| 2 | `constraint_parameter_injection` | constraint_violation |
| 3 | `constraint_refuse_template` | constraint_violation |
| 4 | `argument_grounding_explicit` | incorrect_action_call |
| 5 | `argument_schema_enforcement` | incorrect_action_call |
| 6 | `full_compliance_protocol` | 所有模式组合 |
| 7 | `minimal_guardrails` | 过度约束 |
| 8 | `few_shot_exemplars` | 所有模式 |
| 9 | `db_state_verification` | database_mismatch |
| 10 | `error_recovery_protocol` | tool_call_error |
| 11 | `baseline_no_modification` | 控制组 |

每个假设通过 `prompt_suffix`、`max_steps`、`few_shot` 或 `max_history_tools` 修改 agent 的行为。

## 快速开始 (Quick Start)

### 前置条件 (Prerequisites)

```bash
# Python 3.11+
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# SOPBench 源码 (Bank_Strict 和评估器需要)
git clone https://github.com/Junjie-Ye/SOPBench.git /path/to/SOPBench

# 带有模型的 Ollama (我们使用远程 GPU 服务器上的 qwen3.5:9b)
# 或者任何 OpenAI 兼容的 LLM endpoint
```

### 环境设置

```bash
export PYTHONPATH=/path/to/appleseed-flow:/path/to/SOPBench:$PYTHONPATH
```

### 运行单元测试

```bash
# 311 个测试, ~4 秒
python -m pytest tests/ -x -q
```

### 运行基线 (无假设)

```bash
python tests/run_baseline_smoke.py
# 运行 5 个任务，使用真实的 Bank_Strict，无提示修改
# 当前基线: 0% 通过率 (所有任务都能完成，但在 dirgraph/action 检查中失败)
```

### 运行 Autoresearch 循环

```bash
python -m engine.autoresearch.run_autoresearch \
  --baseline 0.0 \
  --mode react \
  --model qwen3.5:9b \
  --api-base http://192.168.1.136:11434 \
  --tasks-path /absolute/path/to/appleseed-flow/data/bank_tasks.json \
  --max-rounds 5 \
  --threshold 0.05 \
  --max-steps 15 \
  --max-cost-usd 50.0 \
  --input-cost-per-m 0.0 \
  --output-cost-per-m 0.0 \
  --fresh \
  --project-dir /absolute/path/to/experiments/run-name
```

关键标志：
- `--baseline` — 已知的先前通过率 (对于首次使用真实 Bank_Strict 的运行，为 0.0)
- `--mode` — `react` (tool-calling) 或 `fc` (function-calling)
- `--max-rounds` — 假设迭代的次数
- `--threshold` — ACCEPT 的最小改进幅度 (默认为 5pp)
- `--fresh` — 忽略现有的 ledger，从第 0 轮开始
- `--project-dir` — 写入 ledger.jsonl、摘要和报告的位置
- `--tasks-path` — **必须是绝对路径** (当 project-dir 与仓库根目录不同时，相对路径会中断)
- `--think` — 启用 Ollama 的思考模式 (谨慎使用)

### 恢复运行

Autoresearch 会自动从 `ledger.jsonl` 恢复。只需重新运行相同的命令，不加 `--fresh` 即可。

## 仓库结构 (Repository Structure)

```
appleseed-flow/
├── engine/                          # 核心引擎
│   ├── runner.py                    # FlowRunner — 执行已编译的流程
│   ├── schema.py                    # 流程 schema 验证
│   ├── state.py                     # 执行状态管理
│   ├── persistence.py               # 状态持久化
│   ├── llm_ollama.py                # Ollama LLM 适配器
│   ├── llm_mock.py                  # 用于测试的 Mock LLM
│   ├── budget.py                    # Token 预算跟踪
│   ├── errors.py                    # 错误类型
│   │
│   ├── steps/                       # 11 种步骤类型
│   │   ├── agent_loop.py            # ★ LLM驱动的 tool 选择循环
│   │   ├── llm_call.py              # 单次 LLM 调用
│   │   ├── tool_call.py             # 直接的 tool 执行
│   │   ├── branch.py                # 条件分支
│   │   ├── loop.py                  # 迭代
│   │   ├── parallel.py              # 并行执行
│   │   ├── subflow.py               # 子流程调用
│   │   ├── checkpoint.py            # 状态检查点
│   │   ├── human_gate.py            # 人工批准门
│   │   ├── transform.py             # 数据转换
│   │   └── noop.py                  # 空操作占位符
│   │
│   ├── autoresearch/                # ★ Autoresearch 子系统
│   │   ├── run_autoresearch.py      # CLI 入口
│   │   ├── inner_loop.py            # 轮次编排 + ledger
│   │   ├── evaluate_fn.py           # ★ SOPBench ↔ appleseed-flow 粘合剂
│   │   ├── hypothesis_selector.py   # LLM引导的假设选择
│   │   ├── acceptance_gates.py      # ACCEPT/REJECT/EXPLORE 逻辑
│   │   ├── failure_classifier.py    # 失败分类
│   │   └── llm_utils.py             # LLM 调用助手 + 定价
│   │
│   ├── sopbench/                    # SOPBench 适配器
│   │   ├── compiler.py              # ★ 任务 → appleseed-flow YAML 编译
│   │   ├── loader.py                # 任务 JSON 加载
│   │   ├── bank_tools.py            # 银行 tool 定义
│   │   └── cli.py                   # 直接的 SOPBench CLI (仅调试用)
│   │
│   ├── tools/bank/                  # 银行领域 tools
│   │   ├── domain_tools.py          # ★ Tool处理器 (stub + Bank_Strict)
│   │   ├── file_reader.py           # 文件读取 tool
│   │   ├── file_writer.py           # 文件写入 tool
│   │   └── shell_exec.py            # Shell 执行 tool
│   │
│   ├── compiler/                    # 流程编译器
│   │   ├── compiler.py              # YAML → 可执行流程
│   │   ├── bank_sop.py              # 银行 SOP 编译
│   │   ├── bank_task_loader.py      # 任务加载
│   │   └── template_matcher.py      # 模板匹配
│   │
│   ├── hooks/                       # 执行 hook
│   │   ├── doom_loop.py             # 无限循环检测
│   │   ├── token_budget_check.py    # Token 预算执行
│   │   ├── output_guardrail.py      # 输出验证
│   │   └── validate_schema.py       # Schema 验证
│   │
│   ├── templates/                   # YAML 模板渲染
│   ├── notifications/               # Telegram, webhook, stdout
│   └── validation/                  # 静态分析, dry-run, smoke test
│
├── tests/                           # 311 个测试
│   ├── test_evaluate_fn.py          # evaluate_fn 单元测试
│   ├── test_inner_loop.py           # InnerLoop 测试
│   ├── test_hypothesis_selector.py  # 假设选择测试
│   ├── test_acceptance_gates.py     # 门逻辑测试
│   ├── test_failure_classifier.py   # 分类器测试
│   ├── test_e2e_single_task.py      # 端到端单任务测试
│   ├── run_baseline_smoke.py        # 基线运行器 (无假设)
│   └── ...                          # 另外 16 个测试文件
│
├── data/
│   └── bank_tasks.json              # 134 个 SOPBench 银行任务变体 (~1MB)
│
├── experiments/sopbench-bank/       # ★ 实验结果
│   ├── baseline-run/                # 基线 (使用真实 Bank_Strict 为 0%)
│   ├── smoke-run-1/                 # 第一次冒烟测试 (2 个超时)
│   ├── smoke-run-2/                 # 第二次冒烟测试 (0% 通过, 3/5 结构性成功)
│   ├── autoresearch-run-1/          # 多轮优化 (进行中)
│   ├── DESIGN.md                    # 实验设计
│   ├── SMOKE_TEST_PLAN.md           # 冒烟测试计划
│   └── *.md                         # 各种状态/结果文档
│
├── docs/                            # 架构文档
│   ├── DESIGN.md                    # 当前设计
│   ├── DESIGN-v0.0.1.md             # v0.0.1 设计
│   ├── DESIGN-v0.0.2.md             # v0.0.2 设计
│   └── ORIGINAL-REQUIREMENTS.md     # 原始需求
│
├── examples/practical-autoresearch/ # YAML 设计参考 (不执行)
│   ├── autoresearch-loop.yaml
│   ├── autoresearch-round-template.yaml
│   └── autoresearch-telescope.yaml
│
├── DESIGN_AUTORESEARCH_SOPBENCH.md  # ★ Autoresearch 设计文档 (事实来源)
├── .github/workflows/ci.yml         # CI: Python 3.11/3.12/3.13
├── requirements.txt
└── run_autoresearch.sh              # Shell 包装器
```

## 建议阅读顺序 (Key Files to Read First)

如果你是第一次接触这个项目，建议按以下顺序阅读：

1.  **本 README** — 概述和架构
2.  **`DESIGN_AUTORESEARCH_SOPBENCH.md`** — 设计文档，是需要构建内容的事实来源 (source of truth)。
3.  **`engine/autoresearch/evaluate_fn.py`** — 核心的粘合剂：任务如何被编译、运行和评估。
4.  **`engine/steps/agent_loop.py`** — LLM agent 实际上如何执行 tool calls。
5.  **`engine/sopbench/compiler.py`** — SOPBench 任务如何变成 appleseed-flow YAML。
6.  **`engine/tools/bank/domain_tools.py`** — tool 定义和 Bank_Strict 集成。
7.  **`engine/autoresearch/inner_loop.py`** — 轮次编排、望远镜式评估、ledger 写入。
8.  **`engine/autoresearch/hypothesis_selector.py`** — 假设目录和 LLM 选择。
9.  **`experiments/sopbench-bank/baseline-run/baseline_results.json`** — 每个任务的具体结果。

## 外部依赖 (External Dependencies)

### SOPBench (真实评估所需)

克隆到一个已知路径并添加到 PYTHONPATH：

```bash
git clone https://github.com/Junjie-Ye/SOPBench.git ~/.tmp/SOPBench
export PYTHONPATH=$PYTHONPATH:~/.tmp/SOPBench
```

使用的关键 SOPBench 模块：
- `env.domains.bank.bank.Bank_Strict` — 带有完整约束执行的银行环境
- `env.evaluator.evaluator_function_directed_graph` — 官方评估器
- `env.task.get_default_dep_full` — 默认依赖图
- `env.domains.bank.bank_assistant` — 银行助手配置

没有 SOPBench，`evaluate_fn.py` 会回退到 `_evaluate_outcome_fallback` (桩函数，不太准确)。

### Ollama (LLM 后端)

当前设置: `qwen3.5:9b` 运行在 `http://192.168.1.136:11434`

任何 OpenAI 兼容的 endpoint 都可以工作。将 `--api-base` 和 `--model` 传递给 `run_autoresearch.py`。

## 实验结果 (Experiment Results)

### 基线 (真实 Bank_Strict, 无假设)

```
分数: 0/5 通过 (0%)
完成度: 5/5 (100%)
失败原因:
  - dirgraph_violation: 3 (agent 以错误顺序调用 tools)
  - incorrect_action_call: 2 (agent 调用了错误的 tool)
```

所有任务都完成了，但在 SOPBench 严格的评估器下失败了。Agent 执行了 tools，但没有遵循所需的 DAG 顺序。

### 冒烟测试-2 (完整合规协议假设)

```
分数: 0/5 通过 (0%)
失败分布: success=3, missing_action=2
结论: REJECT — 假设导致了“程序性犹豫”
```

增加严格的合规规则让情况变得更糟：有 2 个任务中 agent 完全停止调用 tools。

### GPT-5.4 + DAG Engine v2 (2026-03-26)

```
分数: 107/134 通过 (79.85%)
模型: GPT-5.4 via right.codes
耗时: ~34 分钟

失败细分:
  - action_successfully_called: 22
  - no_tool_call_error: 14
  - action_called_correctly: 11
  - dirgraph_satisfied: 1
  - database_match: 1

失败最多的任务:
  - set_safety_box: 7
  - cancel_credit_card: 6
  - get_loan: 4
  - transfer_funds: 4
```

Tag: `v0.2.0-dag-engine-or-fix`

### GPT-5.4 + DAG Engine v1 (2026-03-26, OR-node 修复前)

```
分数: 63/134 通过 (47.01%)
失败: 54 次 dirgraph_violations (主要失败模式)
根本原因: DAG 引擎将 OR 节点视为“可选，可以跳过”
```

### POC20 对比 (2026-03-26)

| 引擎 | 通过 | 得分 |
|--------|--------|-------|
| DAG v1 (OR 修复前) | 14/20 | 70% |
| DAG v2 (OR 修复后) | 15/20 | 75% |
| 原生 SOPBench | 15/20 | 75% |

### 历史记录 (Stub 时代 — 不可比)

在接入真实的 Bank_Strict 之前 (stub tools 总是返回 success=True):
- react 基线: 67.16% (stub, 无效)
- fc 基线: 59.70% (stub, 无效)

这些数字现在没有意义了 — stub tools 无法执行任何约束。

## Harness 工程原则 (2026-03-26, 09:00–11:30 ADT)

> [English version](README.md)
>
> 从 DAG 引擎 47% -> 80% 的修复周期（从分析到验证修复约 2.5 小时）中提炼：

### 核心原则

**LLM 是执行者，harness 是治理层。LLM 的自由必须被正确、刚性的约束所限制。**

### 七大原则

**1. 大任务拆小，小任务再拆**
134 全量评估失败后，先跑 poc20 定位问题，再对每种失败模式逐一分析。分层验证：unit test -> smoke(poc20) -> full(134)，一层通过再进下一层。

**2. 每一步都要有 hook**
Hook 是观测和干预的入口，没有 hook 就没有可控性。agent_loop 里的每次 tool call，都应有 pre- / post- execution 的 hook 点。

**3. 日志记录一切**
出问题时需要回溯，OR 节点 bug 很快定位，就是因为 eval 日志记录了每个 task 的失败原因和 tool call 序列。

**4. 一个 LLM 执行，另一个审查**
执行与审计分离。LLM 生成 tool call，harness 用独立的确定性逻辑审计合规性，而不是另一个 LLM 的判断。

**5. LLM 调用前：注入正确上下文 (skills, tools, env, memory)**
Guidance 必须是正确的刚性约束。错误的注入比不注入更糟 —— DAG 引擎 v1 告诉 LLM “这些步骤是可选，可以跳过”，LLM 更自信地跳过，得分比 baseline 还低 (47% vs 67%)。

**6. LLM 调用后：检查与审计**
LLM 输出后立刻用刚性约束检查。检查逻辑必须与 ground truth（评估系统的判定逻辑）对齐，不要自己发明语义。用 AND 语义的 `validate_tool_order` 去检查 OR 约束，导致了错误拦截。

**7. 沙箱模拟再执行**
真实执行前先在沙箱验证。poc20 几分钟就能确认修复方向正确 (dirgraph_violation = 0)，再跑 134 全量。

### 关键教训

- **先读懂评估标准，再写实现** —— 阅读 SOPBench 的 evaluator 源码，理解 pass/fail 逻辑，然后对齐你的实现，而不是自创一套。
- **复用 ground truth 逻辑** —— `check_dirgraph_prerequisites` 完全镜像 SOPBench 的 `dfscheck_called_functions`，不重复造轮子。
- **错误的 guidance 不如没有 guidance** —— 如果 guidance 语义与实际约束冲突，不如不给。
- **harness 的每一层（注入、检查、审计、模拟）都必须忠实地代表 ground truth 的刚性约束**。
- **LLM 的能力上限由模型决定，可靠性下限由 harness 的正确性决定**。

## 关键设计决策 (Key Design Decisions)

1.  **纯 Python 执行路径** — YAML 文件是设计参考，Python 代码是运行时。
2.  **望远镜式评估** — 渐进式样本量 (5 → 20 → 134) 和提前停止机制节省了 LLM 成本。
3.  **ledger 中包含每个任务的细节** — 每个 ledger 条目都包括单个任务的通过/失败/原因，便于诊断。
4.  **使用 Bank_Strict 而非 stub** — 必须进行真实的约束执行；stub tools 使 64% 的任务无法测试。
5.  **验收门：3 种结果** — ACCEPT (改进), REJECT (回归), EXPLORE (弱信号)。
6.  **基线为 0%** — 使用真实的 Bank_Strict 和 SOPBench 评估器，qwen3.5:9b 目前通过率为 0%。
7.  **tasks-path 必须是绝对路径** — `run_autoresearch.py` 会执行 `project_dir / tasks_path`，当 project-dir ≠ 仓库根目录时，使用相对路径会出错。

## 已知问题 (Known Issues)

1.  **~~基线 0%~~** — 已解决。DAG 引擎的 OR-node 修复使 GPT-5.4 达到 79.85% (107/134)。剩余的失败是 agent 行为问题（不正确的 action 调用、tool 参数错误），而不是 DAG 逻辑问题。
2.  **剩余 20% 的失败** — 主要由 `action_successfully_called`(22) 和 `no_tool_call_error`(14) 导致。失败最多的任务是 `set_safety_box`(7) 和 `cancel_credit_card`(6)。下一个优化目标：tool 参数的 grounding 和具备约束意识的拒绝能力。
3.  **failure_classifier 与 evaluate_fn 的对齐** — 在 `b6c8a80` 中已修复，但随着更多失败模式的出现，可能需要进一步调整。
4.  **credit_cards 格式** — 一些 SOPBench 任务使用列表格式，而 Bank_Strict 期望字典格式。在 `evaluate_fn.py` 中处理了转换，但可能仍存在边缘情况。
5.  **Ollama 冷启动** — 模型卸载后的第一次调用可能需要 >120 秒。超时设置为 300 秒。

## Appleseed 生态 (Part of Appleseed)

Appleseed Flow 是 [Appleseed](https://github.com/dddabtc/appleseed) — 统一 Agent 系统 — 的流程执行子系统。

| 子系统 | 仓库 | 角色 |
|-----------|------|------|
| Memory | [appleseed-memory](https://github.com/dddabtc/appleseed-memory-releases) | 长期记忆 |
| Flow | **appleseed-flow** (本仓库) | 步骤级流程执行 |
| Orchestrator | [appleseed-orchestrator](https://github.com/dddabtc/appleseed-orchestrator) | 多 agent 协调 |
| Roundtable | [appleseed-roundtable](https://github.com/dddabtc/appleseed-roundtable) | 对抗性决策 |
| Evolution | [appleseed-evolution](https://github.com/dddabtc/appleseed-evolution) | 自我改进 |

## 许可证 (License)

MIT
