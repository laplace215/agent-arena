# Agent Arena — 多 Agent 架构对比与评测框架

> 一句话定位：在统一任务集和 LLM 后端上对比 3 种主流 Agent 架构（Single-LLM / ReAct / Multi-Agent），输出系统性能 trade-off 数据和可视化 dashboard。

---

## 1. 项目背景与动机

### 1.1 现状问题
2026 年 LangChain / LangGraph / CrewAI 让搭 Agent 越来越容易，但**几乎没有公开数据告诉你**：
- 多 Agent 架构什么时候真的比单 Agent 强？
- ReAct 的 reasoning step 在哪些任务上是浪费 token？
- 同一个任务用 GPT-4 / Claude / Mixtral 哪个最划算（成本 × 成功率）？
- Agent 的失败大多是 LLM 错还是 tool-call 错？

业界现有的 benchmark（AgentBench / GAIA / ToolBench）测的是**绝对能力**，**不分架构**。本项目填补这个 gap。

### 1.2 项目核心问题
> 在 50-100 个真实多步任务上，**3 种 Agent 架构 × 3 个 LLM 后端 = 9 种组合**，哪些组合在哪类任务上 Pareto 最优（成功率 vs 成本 vs 延迟）？

### 1.3 为什么这个题目对实习市场有差异化
- 现有候选人 demo：一个 RAG 套壳 / 一个单 Agent 演示 → 看吐了
- 本项目 demo：**比较分析 + finding** → 显式证明候选人有"工程严谨度 + 系统设计思维"
- 自然接 CoDe-KG 复现里展示出来的评测能力（EDC nervaluate + paper 指标反推 + 4 配置消融）

---

## 2. 系统架构

```
┌─────────────────────────────────────────────────────────────────────┐
│                      Streamlit Dashboard                            │
│  ┌───────────────┬───────────────────┬─────────────────────────┐    │
│  │ Run config    │ Live trace        │ Cross-run comparison    │    │
│  │ • agent type  │ • tool calls      │ • success heatmap       │    │
│  │ • LLM backend │ • llm reasoning   │ • cost vs success       │    │
│  │ • task subset │ • token usage     │ • latency distribution  │    │
│  └───────────────┴───────────────────┴─────────────────────────┘    │
└─────────────────────────────┬───────────────────────────────────────┘
                              │
                ┌─────────────▼──────────────┐
                │     Eval Runner            │
                │  for arch in 3 archs:      │
                │    for llm in 3 backends:  │
                │      for task in N tasks:  │
                │        run + trace + score │
                └────┬────────────────────┬──┘
                     │                    │
       ┌─────────────▼────────┐  ┌────────▼─────────┐
       │  Agent Architectures │  │  LLM Backends    │
       │  ┌────────────────┐  │  │  ┌────────────┐  │
       │  │ 1. Single-LLM  │  │  │  │ Mixtral    │  │
       │  │ 2. ReAct       │  │  │  │ (本地)     │  │
       │  │ 3. Multi-Agent │  │  │  │ GPT-4o-mini│  │
       │  │   (LangGraph)  │  │  │  │ Claude     │  │
       │  └────────────────┘  │  │  │ Haiku 4.5  │  │
       └─────────┬────────────┘  │  └────────────┘  │
                 │               └──────────────────┘
       ┌─────────▼──────────────────────────────┐
       │              Tool Layer                │
       │  • web_search   (DuckDuckGo / Tavily)  │
       │  • code_exec    (sandboxed Python)     │
       │  • kg_retrieve  (CoDe-KG 抽的 KG)      │
       │  • file_io      (read/write)           │
       │  • calculator                          │
       └────────────────────────────────────────┘
                              │
       ┌──────────────────────▼──────────────────┐
       │           Trace & Score                 │
       │  • OpenTelemetry / 自实现 trace logger  │
       │  • per-step: cost, latency, tool, error │
       │  • final: success/fail + judge LLM      │
       └─────────────────────────────────────────┘
```

---

## 3. 详细组件设计

### 3.1 Agent 架构（3 种）

#### Arch-1: Single-LLM Baseline
- 把任务 + 所有 tools schema 一次性塞给 LLM，让它输出 JSON action
- 无 reasoning step、无循环
- **对照组**，证明"加架构是否真值"

#### Arch-2: ReAct（LangGraph 实现）
- Thought → Action → Observation 循环
- 最多 10 步
- 论文经典，业界标配

#### Arch-3: Multi-Agent（LangGraph 三角色）
- **Planner**：拆解任务为子任务序列
- **Worker**：每个子任务用 ReAct 执行
- **Critic**：检查子任务输出，决定继续 / 重试 / 改方向
- 角色用同一个 LLM backend，**结构差异不是模型差异**

### 3.2 LLM 后端（2 种，可切换）

| Backend | 用途 | 成本 | 备注 |
|---------|------|------|------|
| Mixtral-8x7B 本地 | 复用 CoDe-KG 已部署 | 免费 | 慢，~30 token/s |
| GPT-4o-mini（走中转 API） | API 主力 | ~$0.15/1M in（中转 1x） | 快、便宜，OpenAI SDK 兼容 |

统一接口 `llm_backend.py`，通过 `--backend openai|mixtral` 切换。

**中转 API 配置示例：**
```python
from langchain_openai import ChatOpenAI
llm = ChatOpenAI(
    model="gpt-4o-mini",
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),  # 形如 https://your-proxy.com/v1
)
```

> **跳过 Claude API 的原因**：用户只有 Claude Pro 订阅（claude.ai），无 console.anthropic.com API key。两家 API 对照只用 OpenAI 即可证明"会切 backend"，不影响 finding。后续可加。

### 3.3 工具层（5 个工具）

| 工具 | 实现 | 任务类型覆盖 |
|---|---|---|
| `web_search` | DuckDuckGo 免费 API（或 Tavily） | 信息检索类 |
| `code_exec` | `subprocess` + `firejail` 沙箱 | 计算 / 数据处理 |
| `kg_retrieve` | Chroma + CoDe-KG 抽的三元组 | 结构化知识查询 |
| `file_io` | 本地文件读写（限制目录） | 文件操作 |
| `calculator` | sympy | 数值计算 |

### 3.4 任务集（50 起步，留口子加到 80）

**设计原则：**
- 每任务标注 "expected steps"（1 / 2-4 / 5+）→ 用于按复杂度切片分析
- 每任务标注 "required tools" → 检查 Agent 是否会选对工具
- 50% 来自现成 benchmark 子集 + 50% 手工新造

**来源（50 任务版）：**
| 任务类别 | 数量 | 来源 |
|---|---|---|
| 信息检索（要 web 或 KG） | 12 | HotpotQA / GAIA 子集 |
| 代码 / 数据处理 | 10 | 手工：CSV 清洗、API 抓取并算统计 |
| 多跳推理 | 10 | HotpotQA 多跳 + CoDe-KG KG 增强题 |
| 工具组合（要 ≥3 工具） | 8 | 手工设计 |
| 易错陷阱（测 Critic） | 10 | 手工：故意有歧义 / 缺信息 |

**扩容到 80 任务时**：每类按比例 + 60%。仅在 50 跑完发现某类型区分度不够时执行。

**示例任务格式（tasks.jsonl）：**
```json
{
  "id": "T001",
  "category": "multi_hop",
  "expected_steps": "2-4",
  "required_tools": ["web_search", "kg_retrieve"],
  "question": "Find the city where Trane is headquartered and its current mayor.",
  "ground_truth": {"city": "Davidson, North Carolina", "mayor": "..."},
  "scoring": "exact_match_dict"
}
```

### 3.5 评测指标

每个 (architecture, backend, task) 组合记录：

| 指标 | 计算方式 |
|---|---|
| **success_rate** | LLM-as-judge（Claude）+ 规则混合 |
| **total_cost** | sum(tokens × price) 全 LLM 调用 |
| **total_latency** | wall clock 任务起始到结束 |
| **tool_call_count** | 总工具调用次数 |
| **tool_failure_rate** | 工具调用返回 error 的占比 |
| **avg_steps** | Agent 内部步数（ReAct/Multi 才有意义） |
| **token_efficiency** | success / tokens（每千 token 解决的任务数） |

### 3.6 Dashboard 关键视图

#### View 1：Run Config
- 选 architecture / backend / task 子集
- 一键 trigger run
- 实时显示进度条 + 失败 log

#### View 2：Live Trace
- ReAct loop 可视化（Thought → Action → Observation）
- Multi-Agent 时画 Planner ↔ Worker ↔ Critic 通信
- token 计数 + 累计成本实时显示

#### View 3：Cross-Run Comparison（核心卖点）
- **Heatmap**：9 组合 × 5 任务类别 → 成功率
- **Pareto 散点图**：x=cost, y=success_rate, color=architecture
- **Stacked bar**：每架构的失败原因分布（LLM 错 / 工具错 / 超时）
- **Per-task drill-down**：选一个任务看 9 种实现的 trace

---

## 4. 技术栈

| 层 | 选型 | 理由 |
|---|---|---|
| Agent 框架 | LangGraph | 比 LangChain 老 Agent API 更现代、官方推荐 |
| LLM 客户端 | LangChain 统一接口 | 一行切 backend |
| 向量库 | Chroma | 本地、零运维 |
| Trace | OpenTelemetry + 自定义 logger | 不锁定 LangSmith |
| UI | Streamlit | 比 Gradio 数据展示强 |
| 沙箱 | firejail (Linux) | 比 docker 轻量 |
| 数据存储 | SQLite + Parquet | 比 JSON 快、可重复查询 |

**依赖（requirements.txt 估算）：**
```
langgraph >= 0.2
langchain-core >= 0.3
langchain-openai          # 支持 base_url，自动适配 OpenAI 中转
chromadb
streamlit
plotly
opentelemetry-api
opentelemetry-sdk
duckduckgo-search
sympy
firejail (apt 装)
```

---

## 5. 时间表（实际可执行版）

**总组合数**：3 架构 × 2 后端 = **6 组合**（不是原来 9）
**总实验数**：50 任务 × 6 组合 = **300 次 run**

### Week 1：基建
| Day | 工作 | 验收 |
|---|---|---|
| Day 1 | 项目骨架 + Streamlit Hello World + 2 个 LLM backend 切换跑通 | 能在 UI 切 OpenAI/Mixtral 让它说 "hi" |
| Day 2 | 5 个 tool 实现 + 单测 | 每个 tool 在 REPL 跑通 |
| Day 3 | Arch-1 (Single-LLM) + Arch-2 (ReAct) 实现 | 给一个任务能跑出答案 |
| Day 4 | Arch-3 (Multi-Agent) + LangGraph 编排 | 三角色能通信完成任务 |
| Day 5 | Eval runner + trace logger + SQLite 落盘 | 跑 5 任务能生成完整 trace |

### Week 2：任务集 + 评测 + 可视化
| Day | 工作 | 验收 |
|---|---|---|
| Day 6 | 任务集 50 个：HotpotQA 抽 22 + 手工 28 | tasks.jsonl 完整 |
| Day 7 | LLM-as-judge scorer + 规则 scorer 混合 | 5 任务 × 6 组合的 score 出来 |
| Day 8 | 全量 50 × 6 = 300 次跑（重）+ 监控失败 | 至少 80% 任务跑完 |
| Day 9 | Dashboard 三个 view 全部接上数据 | 截图能放 README |
| Day 10 | README + GitHub push + 录 demo 视频（3 min） | 别人能 clone + run |

**实测时间预算（50 任务 × 6 组合）：**
- API 部分（3 架构 × OpenAI）：~2.5 h
- Mixtral 部分（3 架构 × 本地）：~10 h
- 两段可并行（API 跑时 Mixtral 也在跑），墙钟 **~10-12 h**
- API 成本（GPT-4o-mini 走中转）：**$3-5**

**Buffer：周末预留处理 LLM API rate limit / 任务设计 bug 等意外**

---

## 6. 关键 finding 设计（预测 + 验证）

写 PRD 时就预设要回答的"故事点"，跑完数据再回填具体数字：

### Hypothesis 1
> Multi-Agent 在 ≤2 步任务上**反而拖后腿**（Planner+Critic 开销 > 收益），≥5 步任务上有优势。

→ 用 expected_steps 字段切片验证，画"步数 × 架构胜率"折线图。

### Hypothesis 2
> Mixtral 本地虽免费，但 **tool-call 准确率显著低于** Claude/GPT，导致重试成本反超 API。

→ 算每个 backend 的 tool_failure_rate × 重试 token 消耗。

### Hypothesis 3
> ReAct 单 Agent + GPT-4o-mini 在 **80% 任务上是 Pareto 最优**，Multi-Agent 的复杂度只在剩 20% 任务上回本。

→ Pareto 散点图直接看。

**任何一个 finding 成立都是简历卖点。**

---

## 7. 交付物清单

### 7.1 代码与文档
- [ ] GitHub repo，README 配 dashboard 截图
- [ ] `requirements.txt` + `setup.sh` 一键装
- [ ] `tasks.jsonl` 完整任务集
- [ ] Streamlit dashboard 可本地跑
- [ ] 3-min demo 录屏挂 README

### 7.2 数据与图
- [ ] `results.parquet`：全部 450 次 run 的原始数据
- [ ] `figures/`：核心图 5-8 张（heatmap / pareto / 失败分布 …）
- [ ] `FINDINGS.md`：3 个 hypothesis 的验证结果 + 解释

### 7.3 简历可写的卖点
| 句式 | 你要回填的数字 |
|---|---|
| "Built a benchmark + eval framework comparing 3 agent architectures × 2 LLM backends on 50 tasks across 5 categories" | （fixed 数字） |
| "Discovered multi-agent architectures hurt performance on tasks ≤K steps; pay off only on ≥M-step tasks" | K, M |
| "Demonstrated local Mixtral vs OpenAI API tradeoff: ~X% cheaper but Y% lower tool-call accuracy → Z% higher retry cost" | X, Y, Z |
| "Built Streamlit dashboard with live trace, Pareto comparison, per-task drill-down" | （直接放 demo 链接） |

---

## 8. 风险与对策

| 风险 | 概率 | 影响 | 对策 |
|---|---|---|---|
| OpenAI/Anthropic API rate limit | 中 | 跑分卡住 | 加 retry + 把任务分批夜里跑 |
| Mixtral 本地推理太慢导致 9 组合跑不完 | 高 | 时间线滑 | 先用 Mistral-7B 替代 Mixtral 做 baseline，Mixtral 只跑 20 任务对比 |
| LLM-as-judge 评分不稳 | 中 | finding 不可信 | 同任务用 3 个 judge LLM 投票 + 抽 10% 人审 |
| Multi-Agent LangGraph 复杂度高 debug 慢 | 中 | Day 4 卡壳 | 准备好 LangGraph 官方 multi-agent 模板，最多花 1 天魔改 |
| 任务集设计偏 / 没区分度 | 高 | finding 看不出 | Day 6 跑 5 任务 × 9 组合先看分布，差的当天替换 |

---

## 9. 与 CoDe-KG 的关联

| CoDe-KG 沉淀 | Agent Arena 复用 |
|---|---|
| Mixtral-8x7B 4-bit 本地部署 | Mixtral backend 直接接 |
| 抽出来的 4000 三元组 | 灌进 Chroma 作为 `kg_retrieve` 工具的数据源 |
| EDC 评测严谨度 | scorer 的多指标设计沿用 |
| sentence-bert 关系归一化 | tool 输出去重 / 答案归一化 |
| paper_metrics.py 那套对照表 | dashboard 的对比视图模式 |

→ 简历两条项目可以**双向 cross-reference**：CoDe-KG 是 Agent 的 KG 工具数据源，Agent 是 CoDe-KG 抽取产物的下游应用。

---

## 10. 决策点（已 confirmed 2026-05-24）

| # | 决策点 | 最终选择 | 备注 |
|---|---|---|---|
| 1 | LLM 后端 | **OpenAI（中转）+ Mixtral 本地** | 跳过 Anthropic API，用户只有 Claude Pro，无 console API key；后续可加 |
| 2 | 任务集大小 | **50 起步，留口子加到 80** | 50 任务跑完 ~10-12 h，API 成本 $3-5，性价比最高 |
| 3 | Multi-Agent 框架 | **LangGraph** | LangChain 官方推动方向，老 AgentExecutor 已 legacy |
| 4 | README 点名 CoDe-KG | **点名** | 双项目互相引用，简历闭环故事感强 |

---

## 11. 下一步

- [x] 用户确认这份 PRD（4 决策点全部 confirmed 2026-05-24）
- [ ] 我建仓库骨架 + Day 1 跑通 OpenAI + Mixtral 双 LLM backend
- [ ] 每 Day 结束 commit + 写 daily log，方便后续写 README / 写简历
