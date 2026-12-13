---
name: wash
description: WASH（Which Agent and Skill Hot）—— 采集 GitHub 上热门的 AI Agent / Skill / MCP / 插件 / 规则集项目，结合用户偏好画像自动计算匹配度并给出个性化推荐，生成中文双榜单清单（总收藏榜 + 近一周激增榜），在用户确认编号后才执行安装。当用户想了解 GitHub 上热门的 agent/skill、想找值得安装的工具、想按自己的偏好/场景筛选 agent 与 skill、或说"有哪些热门 skill"、"推荐 agent"、"WASH 一下"时使用本技能。
agent_created: true
---

# WASH — Which Agent and Skill Hot

## Overview

WASH 做三件事：**采集** GitHub 上热门的 AI Agent / Skill 项目及其热度数据；**按用户偏好自动推荐**（核心）；生成中文清单供用户选择安装。WASH 只推荐、不自行安装——只有用户明确回复要装的编号后才安装。

关键差异点：**自动推荐**。WASH 维护一份持久化的用户偏好画像，把每个候选项目自动打标签后与画像计算匹配分，过滤不符合约束的项目，输出"最契合你"的 Top-N 并给出推荐理由。

## 目录与数据位置

- 脚本：`scripts/`（wash_lib.py 公共库、collect.py 采集、recommend.py 推荐、profile.py 画像、report.py 清单、notify.py 暴富猫播报）
- 参考：`references/`（taxonomy.md 标签法、data_sources.md 数据源真实性、installation.md 安装规范）
- 模板：`assets/report_template.md`
- 用户数据（**与 skill 本体分离，更新 skill 不丢数据**）：`~/.workbuddy/wash/`
  - `preference.json` 偏好画像
  - `candidates.json` 最近候选池
  - `recommendation.json` 最近推荐结果
  - `installed.json` 已安装记录
  - `notify_state.json` 上次播报指纹（供 only_if_new 去重）

## 工作流

### Step 0 — 读取/建立偏好画像（每次必做）

先确保画像存在并查看：`python scripts/profile.py init` （幂等，已存在则跳过）然后 `python scripts/profile.py show`。

- `init` 会在首次使用时创建默认画像 `~/.workbuddy/wash/preference.json`。
- **主动确认偏好**：用一次简短提问了解用户场景（不要长问卷），至少覆盖：
  1. 主要用途领域（设计/前端、PPT/文档、编码质量、数据分析、科研、营销、安全、日常效率）→ `set-domains`
  2. 使用的宿主工具（WorkBuddy / Claude Code / Cursor / Codex 等）→ `set-hosts`
  3. 风险与约束底线（是否接受需 API Key、联网、含脚本、license 不明、高危安全类）→ `set-risk`
- 若用户说"按默认来"或无法交互（自动化场景），使用默认画像并**在输出里注明"使用默认偏好，可随时调整"**，不要卡住流程。
- 用户偏好也可以从当前对话推断并更新画像（如用户说"我不装红队工具"→ `set-domains security:0.0` 且 `set-risk max_level=medium`）。

画像操作命令详见 `python scripts/profile.py -h` 与 `references/taxonomy.md`。

### Step 1 — 采集候选（collect）

```bash
python scripts/collect.py                 # 完整采集（约 1-2 分钟，受 search 限流）
python scripts/collect.py --quick         # 快速预览（4 组查询）
python scripts/collect.py --no-web        # 只用 GitHub API
```

采集逻辑与数据真实性见 `references/data_sources.md`。要点：
- 总 stars 一律用 `/repos/{owner}/{repo}` 实时核对；
- 无 token 时带时间戳 stargazers 返回 401，7 日增长用 Trending 周增 / HotSkills 增长率**估算并标注**，绝不编造；
- 若本轮采集因限流/不可达失败，可复用已有 `candidates.json` 并在输出里说明数据时间。

### Step 2 — 自动推荐（核心，recommend）

```bash
python scripts/recommend.py --out ~/.workbuddy/wash/recommendation.json
```

这一步会自动：给每个候选打 domain/category/host/risk 标签 → 按画像权重打分 → 硬过滤（黑名单、超风险上限、违反约束、已安装）→ 按匹配分排序 → 输出 Top-N（数量取画像 `top_n`）。打分与标签规则见 `references/taxonomy.md`。

检查推荐结果里 `recommended` 是否为空：
- 若为空，说明画像约束过严或候选不足 → 提示用户放宽 `risk` / `categories` / `domains`，或用默认画像重跑，不要空手交付。
- 正常情况进入清单生成。

### Step 3 — 生成中文清单（report）

```bash
python scripts/report.py --rec ~/.workbuddy/wash/recommendation.json --out <输出路径>/WASH清单_<日期>.md
```

清单包含：数据说明、总收藏榜（Top 15）、近一周激增榜（Top 15）、优先安装建议、确认话术。每项含名称/链接、功能、类别、运行要求、总 stars、近 7 日新增（估算+来源）、风险提示、维护状态、匹配理由。生成后用 `present_files` 交付给用户。

### Step 4 — 确认后安装（install）

**绝不自动安装。** 清单发出后等待用户回复编号。收到明确确认后：

1. 把编号映射到 `recommendation.json` 的 `recommended` 数组（映射有歧义先问清楚）。
2. 按 `references/installation.md` 的类别路径安装：
   - 技能市场技能 → 市场安装能力；
   - GitHub skill 仓库 → `npx skills add <owner/repo>`，失败则 codeload zipball 降级，复制到 `~/.workbuddy/skills/<name>`；
   - agent / connector / expert → 先说明安装方式与授权需求，得到同意后再操作；
   - MCP → 写入 `~/.workbuddy/mcp.json` 并提示用户信任。
3. 风险为 high/critical 的项目，安装前按 installation.md 额外确认授权。
4. 安装成功后 `python profile.py add-installed <owner/repo>` 记录，避免下次重复推荐。
5. 如实报告安装结果，失败则说明失败阶段，不谎报成功。

## 快速命令速查

```bash
P="C:/Users/Administrator/.workbuddy/skills/wash/scripts"
python "$P/profile.py" show
python "$P/profile.py" set-domains design_ui:0.9 ppt_docs:0.8 security:0.0
python "$P/profile.py" set-risk max_level=medium require_license=false allow_api_key=true
python "$P/collect.py"
python "$P/recommend.py" --out "C:/Users/Administrator/.workbuddy/wash/recommendation.json"
python "$P/report.py" --rec "C:/Users/Administrator/.workbuddy/wash/recommendation.json" --out "<输出>.md"
python "$P/notify.py" --style lively          # 暴富猫播报文案
```

## 定时更新与暴富猫通知

WASH 支持**个性化更新频次**与**由暴富猫发消息通知**，两者都由 WorkBuddy 的自动化任务（automation）驱动，画像里的 `schedule` / `notify` 字段记录用户意图。

### 更新频次（schedule）

用 `profile.py set-schedule` 设置，支持：
- `daily 09:00` 每天；`weekdays 09:00` 工作日；`weekly MO,WE,FR 09:00` 每周指定日；`every_n_days 3 09:00` 每 N 天；`off` 关闭。
- 设置后需创建/更新对应的 automation（用 `automation_update` 工具），把返回的 id 用 `set-automation-id <id>` 回填画像。
- automation 的 RRULE 由频次映射：daily→`FREQ=DAILY;BYHOUR=9;BYMINUTE=0`；weekdays→`FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=9;BYMINUTE=0`；weekly→`FREQ=WEEKLY;BYDAY=...;BYHOUR=9;BYMINUTE=0`；every_n_days→`FREQ=DAILY;INTERVAL=N;BYHOUR=9;BYMINUTE=0`。
- automation 的 prompt 必须自包含（写明读画像、采集、推荐、生成清单、播报的完整步骤），调度信息只放工具的 RRULE 字段，不写进 prompt。

### 暴富猫通知（notify）

**暴富猫是 WorkBuddy 的内置形象，没有独立的机器人 API 或 webhook。** 所谓"由暴富猫发消息通知"，实现为：自动化任务运行 WASH 后，把 `notify.py` 生成的播报文案通过 WorkBuddy 的消息通道推送（自动化 Overview 用 `send_automation_result`，对话里用普通回复），并以暴富猫署名与口吻呈现。这是 WorkBuddy 原生支持的通知路径，无需额外连接器。

- `notify.py` 读取 `recommendation.json` 与画像，按 `style`（lively 活泼 / concise 简洁 / formal 正式）生成短播报；`--json` 可输出结构化结果供程序消费。
- `include_top` 控制点名推荐数量，`include_surge` 控制是否播报激增冠军，`only_if_new=true` 时推荐列表与上次相同则跳过播报。
- 自动化任务里：生成清单后用 `notify.py --json` 取文本，调 `send_automation_result` 推送该文本（这就是暴富猫的消息）；有交付文件时用 `present_files` 附上清单。
- 若将来暴富猫开放了独立接口/频道，只需在 notify.py 增加一个投递分支，画像的 notify 配置可继续复用。

## 注意

- Windows 环境用 `python`；脚本路径含空格时用引号包裹。
- 不要修改 `~/.workbuddy/wash/` 里的用户数据（画像/已安装记录），除非用户明确要求。
- 涉及联网抓取时遵守 data_sources.md 的不可达处理；任何数据缺失如实说明。
