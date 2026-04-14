# AutoHarness × appleseed-flow：论文分析与集成方案

论文：**AutoHarness: Improving LLM Agents by Automatically Synthesizing a Code Harness**
arXiv：https://arxiv.org/abs/2603.03329
PDF：https://arxiv.org/pdf/2603.03329
原文：https://mp.weixin.qq.com/s/wJshxa4DrErvWpLD2J9Z3A
来源：楠楠的杂货铺（2026-03-27）

## 一句话概括

78% 的 LLM Agent 失败不是因为策略差，而是因为"走出非法步骤"。AutoHarness 让 LLM 自己写代码来约束自己，结果小模型（Gemini-2.5-Flash）加了约束层后反超大模型（Gemini-2.5-Pro），纯代码策略（推理成本≈0）甚至打败了 GPT-5.2-High（花费 $640）。

## 1. 问题：约束满足瓶颈

AutoHarness 聚焦在 **动作适用性问题**：Agent 提出的动作，环境根本不允许。

关键数据：Kaggle GameArena 国际象棋竞赛中，Gemini-2.5-Flash 78% 的败局是因为走出非法棋步，不是策略失败。

瓶颈不是"不够聪明"，而是 **在约束下的接口正确性**。

LLM 失败的原因：
- 合法动作空间随状态变化，是脆弱的
- 观测是文本字符串，不是结构化 API
- 模型每步都要从上下文推断规则
- 小格式错误在严格环境里是致命的
- 环境反馈稀疏、延迟、严厉

## 2. 方法：代码即约束层

核心思想是让 LLM 合成 Python 函数（如 `propose_action(obs)`、`is_legal_action(obs, action)`），然后从失败轨迹迭代改进。

### 搜索框架

| 组件 | 作用 |
|------|------|
| **Refiner（精炼器）** | 基础 LLM（论文用 Gemini-2.5-Flash），充当代码变异算子 |
| **Critic（批评器）** | 收集环境执行反馈——非法动作、错误、崩溃痕迹 |
| **Evaluator（评估器）** | 通过并行回放计算启发式质量（10 个并行环境，最多 1000 步） |
| **搜索** | 树搜索 + Thompson 采样——在探索新代码变体和精炼已有代码之间平衡 |

### 迭代次数
- 合法性约束：平均 **14.5 次迭代**，32 个核心游戏中 19 个在 <10 次内解决
- 完整代码策略：平均 **89.4 次迭代**，上限 256 次

## 3. 三种约束模式

| 模式 | 描述 | 推理时需要 LLM |
|------|------|---------------|
| **动作过滤器** | harness 生成合法动作，LLM 从中选择 | 需要 |
| **动作验证器**（主模式） | LLM 提议 → harness 检查 → 不合法则拒绝并重试 | 需要 |
| **Harness-as-Policy** | 纯代码策略，无 LLM | **不需要** — 零 token |

验证器模式最适合直接复用于现有 Agent 系统。Policy 模式对稳定 workflow 最具成本优势。

## 4. 关键结果

### 合法性
- 78% → **100% 合法动作率**（145 个 TextArena 游戏全部达成）

### 双人游戏（16 个游戏，每局 40 场）
- AutoHarness（Flash+harness）vs Gemini-2.5-Pro：**56.3% 胜率**（赢 9/16）
- AutoHarness vs 原版 Flash：**64.8% 胜率**（赢 12/16）

### 单人游戏（16 个游戏，每局 20 场）

| 方法 | 平均奖励 | 推理成本 |
|------|---------|---------|
| Harness-as-Policy | **0.870** | ≈$0 |
| GPT-5.2-High | 0.844 | ~$640 |
| AutoHarness（Flash+harness） | 0.745 | 中等 |
| Gemini-2.5-Pro | 0.707 | 中等 |
| GPT-5.2 | 0.635 | 中等 |

## 5. 局限性

1. **每个环境单独合成** — 没有跨任务泛化
2. **排除自由文本游戏** — 对开放性对话不适用（排除 9 个：Mafia、Codenames 等）
3. **双人游戏的纯代码策略未展示** — 需要对手建模/搜索
4. **没有完整世界模型** — 只做合法性检查，不做状态模拟
5. **完整策略成本更高** — 89.4 次迭代 vs 合法性检查的 14.5 次

## 6. 与 appleseed-flow 的关联

### 当前 appleseed-flow 模式

```
注入约束 → 调用 LLM → 审计 → 拒绝/重试
```

这正是论文的 **Harness-as-Action-Verifier** 模式。我们已经有这个模式了。

### AutoHarness 增加了什么

论文的贡献不是验证器模式（我们已经有了），而是 **验证器是从失败 traces 合成的代码**，不是手工写或基于 LLM 的。

当前 appleseed-flow 的审计：
- DAG 前置条件检查（确定性 ✓）
- 约束树评估（确定性 ✓）
- 业务规则执行（混合 ✓）
- 基于 LLM 的质量判断（通常慢且不确定 ✗）

AutoHarness 建议的改进：
- 从失败 traces 合成 **窄符号化验证器**
- 把验证器代码作为一等 artifact（版本化、测试、复用）
- 把"经验"编译成代码，而不是改 prompt

### 在 appleseed-flow 中最适用的部分

| appleseed-flow 审计类型 | AutoHarness 适用度 |
|---------------------|------------------|
| tool-call 参数校验 | **强** — schema 检查，完全像合法性检查 |
| SQL/query 语法验证 | **强** — 结构化、确定性 |
| API 前置条件检查 | **强** — 状态机合法性 |
| 副作用保护 | **强** — 外部动作前检查 |
| 业务规则执行 | **中** — 部分规则可编码 |
| LLM 回答质量 | **弱** — 语义的，难合成代码 |

最适合做代码验证器的是：**确定性的、schema 约束的、工具使用**部分。

### 3 个可移植 idea

1. **从失败合成验证器** — 工具调用反复失败时，让 LLM 从失败 traces 写 `is_valid_tool_call(args)` 检查器
2. **验证器代码作为一等 artifact** — 版本化保存、测试通过、像 flow YAML 一样重要
3. **稳定 workflow 编译为代码** — 成功的确定性路径编译为 Python，只在不确定分支才调 LLM

## 7. 具体 A/B 实验方案

### 目标
衡量合成代码验证器 vs 纯 prompt 重试在重复结构化 workflow 中的成功率、延迟和成本差异。

### 候选 workflow
选一个高频 appleseed-flow 任务：
- 有明确合法性约束（tool-call 参数校验最佳）
- 结果可机器检查
- 有足够流量（>50 次运行）

### 对照组（当前）
```
注入约束 → 调用 LLM → 现有检查器审计 → 不合法 → 用 prompt 反馈重试
```

### 实验组（AutoHarness 启发）
```
注入约束 → 调用 LLM → 运行合成的验证器 → 被拒绝 → 用验证器生成的理由重试
→ 定期从误判/漏判改进验证器
```

### 验证器合成方法
1. 收集 20-50 条最近的失败 traces
2. 用 Refiner LLM 合成：`is_valid_X(args)`——拒绝已知失败，接受正确情况
3. 在所有收集的 traces 上测试
4. 如果有误判/漏判，用反馈改进
5. 重复直到收敛（简单验证器通常 3-5 次迭代）

### 指标

**主要指标：**
- 首次通过率（一次通过的比例）
- 总体任务成功率
- 下游拒绝率

**次要指标：**
- 每个成功任务的重试次数
- p50/p95 延迟
- 每个任务的 token 成本
- 有害/违规动作尝试率

**诊断指标：**
- 验证器精确率/召回率（vs 实际下游失败）
- 误拒率（好动作被拒绝）
- 漏判率（坏动作被放行）

### 预期好的结果
- 首次通过率 ↑15-30%
- 重试次数 ↓40-60%
- token 成本 ↓30-50%
- 无增加的误拒
- 验证器运行 <5ms（vs LLM 审计 ~200ms）

### 后续：Harness-as-Policy

验证器效果好后，下一步：
- 窄 workflow 合成确定性代码规划器
- 常见情况纯代码处理
- 不确定分支才调 LLM
- 衡量：能把多少比例的 workflow 编译出 LLM 循环？

### appleseed-flow 实现方案

需要的改动：
1. 添加 `synth_verifier` step type
2. step 流程：加载失败 traces → 喂给 LLM → 获得 Python 代码 → 运行 → 在测试集上验证
3. 通过后保存为可复用 artifact
4. 接入 agent loop 作为可选的预审计阶段
5. 记录指标：验证器审计 vs prompt 审计对比

### 成本估算
- 合成：约 50 次 LLM 调用 × ~500 token = ~25k token（$0.075，用 GPT-5.4）
- 合成后：每执行一次近乎零成本
- vs LLM 审计：~200 token/次 × 100 次 = ~20k token/session（$0.06/session）
- 长期收益：验证器是所有未来运行分摊的一次性成本

## 8. 建议

### 短期（下一个实验）
1. 选一个 tool-call workflow 跑 A/B 实验
2. 衡量上述指标
3. 如果效果好，扩展到 3-5 个 workflow

### 中期
1. 在 appleseed-flow 中添加合成验证器作为一等 step type
2. 建立验证器库——版本化、测试、per-workflow
3. 添加验证器迭代改进循环（反馈→代码更新→重新测试）

### 长期
1. 探索稳定流程的 harness-as-policy
2. 把成功模式回编译为 flow YAML 模板
3. 建 "appleseed-flow → 纯代码" 编译 pipeline（common case）
4. 测试需要对手建模的 2P 场景

## 参考

- 论文：https://arxiv.org/abs/2603.03329
- TextArena：https://github.com/LeonGuertler/TextArena
- 相关：appleseed-flow agent_loop，engine/steps/agent_loop.py
- 相关：appleseed-flow DAG engine，engine/sopbench/dag_engine.py
