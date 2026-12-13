# WASH 标签分类法

推荐引擎依赖统一标签。每个候选仓库会被自动打上 4 类标签：domain（领域）、category（类型）、host（宿主）、risk（风险），并附 flags（能力/约束布尔标记）。自动分类逻辑在 `scripts/wash_lib.py::classify()`，基于仓库名称、描述、topics、README 提示词的关键词匹配。

## 1. Domain（领域）— 决定"是否契合用户偏好"

| 标签 | 含义 | 典型关键词 |
|---|---|---|
| design_ui | 设计 / UI / 前端审美 | design, ui, ux, frontend, css, brand, website, tailwind, aesthetic |
| ppt_docs | PPT / 文档 / 办公 | ppt, pptx, presentation, slide, docx, pdf, xlsx, office, document |
| coding_quality | 编码质量 / TDD / 审查 | tdd, code review, refactor, debug, testing, engineering, methodology |
| security | 安全 / 红队 / 逆向 | security, red team, pentest, vulnerability, exploit, reverse, hacking |
| data_viz | 数据 / 图表 / 可视化 | diagram, chart, graph, visualization, architecture, analytics |
| marketing | 营销 / SEO / 文案 | marketing, seo, copywriting, growth, content |
| research | 科研 / 学术 / 论文 | research, academic, scientific, paper, scholar |
| productivity | 记忆 / 编排 / 效率 | memory, context, planning, workflow, orchestration, harness |
| agent_framework | Agent 框架 / 多智能体 | agent framework, multi-agent, swarm, agentic, agent skills |
| general | 无法归类兜底 | — |

一个仓库最多取命中词数最多的前 2 个 domain。用户在偏好画像里给每个 domain 一个 0–1 权重，推荐时取该仓库 domain 中权重最高者参与打分。

## 2. Category（类型）

优先级从高到低匹配（先命中先定）：mcp → ruleset → plugin → app → cli → skill_collection → agent → framework → skill。

| 标签 | 含义 |
|---|---|
| mcp | MCP server / Model Context Protocol |
| ruleset | 规则集 / 指南 / checklist / cursorrules / DESIGN.md |
| plugin | 插件 |
| app | 桌面应用 / GUI / studio / dashboard |
| cli | 命令行工具 |
| skill_collection | 技能合集 / awesome 列表 |
| agent | Agent / 助手 / 机器人 |
| framework | 框架 |
| skill | 单个技能 |

## 3. Host（宿主）— 决定"用户能不能用"

claude_code / workbuddy / cursor / codex / gemini_cli / copilot / generic_agent。

- 若描述里出现具体宿主关键词，记为对应宿主；
- 否则记为 `generic_agent`（通用 SKILL.md / agent skills 标准），推荐时按 0.7 兼容分处理；
- 用户画像的 hosts 与项目 hosts 有交集 → 满分；完全不兼容 → 0.15 并降权。

## 4. Risk（风险）— 决定"是否通过硬过滤"

级别 low < medium < high < critical，取命中最高级别关键词。

| 级别 | 触发关键词 | 典型项目 |
|---|---|---|
| critical | red team, attack chain, exploit, c2, reverse engineering, 渗透, 攻击链 | Decepticon、逆向工具 |
| high | vulnerability, bug bounty, pentest, security, 漏洞挖掘, 红队 | Claude-BugHunter、security-audit |
| medium | shell, api key, remote, docker, proxy, 脚本, 联网, 远程控制 | orca、claude-code、含脚本 skill |
| low | 无以上命中 | 纯 Markdown 规则集 |

用户画像 `risk.max_level` 是硬性上限：超过上限的项目在推荐结果里 `match=false`，不会进入推荐列表。

## 5. Flags（能力/约束标记）

| 标记 | 含义 | 用途 |
|---|---|---|
| requires_api_key | 是否需要 API Key | 用户 `allow_api_key=false` 时过滤 |
| requires_network | 是否联网 | 用户 `allow_network=false` 时过滤 |
| has_scripts | 是否含脚本 | 用户 `allow_scripts=false` 时过滤 |
| license_ok | license 是否明确（非 None/NOASSERTION） | 用户 `require_license=true` 时过滤 |

## 6. 打分公式

```
score = w.domain    * max(用户对项目各 domain 的权重)
      + w.category  * (类别在偏好内 ? 1.0 : 0.3)
      + w.host      * (宿主交集 ? 1.0 : generic ? 0.7 : 0.15)
      + w.hotness   * (0.5*stars归一化 + 0.5*近7日增长归一化)
      + w.risk_fit  * (通过硬约束 ? (low/medium?1.0:0.7) : 0)
```

默认权重：domain 0.35 / category 0.15 / host 0.15 / hotness 0.20 / risk_fit 0.15。可在偏好画像里调整。
硬过滤：黑名单、超过风险上限、违反 flags 约束的项目 `match=false`；已安装项目标记但不重复推荐。
