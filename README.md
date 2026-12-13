# WASH — Which Agent and Skill Hot

> 从 GitHub 发现真正值得安装的热门 AI Agent / Skill，并按**你的偏好**自动推荐。

WASH 是一个 [WorkBuddy](https://www.workbuddy.cn/) 用户级技能（Skill）。它多源采集 GitHub 上的热门 AI Agent / Skill / MCP / 插件 / 规则集项目，结合你的偏好画像（领域、宿主工具、风险底线、已安装/黑名单）自动打标签、加权打分、硬性过滤高风险项，输出个性化的中文双榜单清单，并在**你确认编号后**才执行安装。

---

## ✨ 核心特性

- **多源热榜采集** — GitHub API 实时核对 stars；无 token 时用 GitHub Trending 官方周增 + HotSkills.dev 增长率近似近 7 天新增，**如实标注「估算」，绝不编造数据**。
- **持久化偏好画像** — 存于 `~/.workbuddy/wash/preference.json`，独立于 skill 本体，更新 skill 不丢画像。维度含领域权重、宿主工具、偏好类别、风险约束、已安装、黑名单、更新频次、通知设置。
- **★ 按偏好自动推荐** — 自动给候选打 `domain / category / host / risk` 标签，按权重计算匹配分（领域 0.35 + 类别 0.15 + 宿主 0.15 + 热度 0.20 + 风险契合 0.15），硬过滤违反约束/超风险/已装的项目，输出 Top-N 并**逐条给出推荐理由**。
- **中文双榜单** — 总收藏榜 + 近一周激增榜，每项含链接、功能、类别、运行要求、stars、7 日新增、趋势、安装方式、维护状态、风险提示、推荐理由。
- **定时更新 + 暴富猫播报** — 可设每日/工作日/每周/每 N 天自动更新；生成暴富猫口吻的短播报，经自动化任务消息通道推送。
- **确认后才安装** — 绝不自行安装。按类别走不同路径（技能市场 / `npx skills add` / agent 授权 / MCP 配置），high/critical 风险额外确认，装完自动记入已安装。

## 📦 安装

### 方式一：直接复制到 WorkBuddy 技能目录（推荐）

```bash
# 克隆仓库
git clone https://github.com/watingyu/wash.git

# 复制技能目录到 WorkBuddy 用户级技能目录
# Windows
xcopy /E /I wash\skill C:\Users\<你>\.workbuddy\skills\wash
# macOS / Linux
cp -R wash/skill ~/.workbuddy/skills/wash
```

> 本仓库的 `skill/` 目录即 skill 本体，直接复制即可；不需要额外下载 zip。也可在最外层用 `zip -r wash.zip skill` 自行打包分发。

安装后在 WorkBuddy 里说 **「WASH 一下」** 或 **「用 WASH 找找热门 skill」** 即可触发。

### 方式二：作为独立脚本运行

需要 **Python 3.6+**（仅用标准库，无需 pip 安装依赖）：

```bash
cd skill/scripts   # 若从 zip 安装，则进入解压后的 wash/scripts

# 1) 初始化偏好画像
python profile.py init

# 2) 设置你的偏好
python profile.py set-domains design_ui:0.9 coding_quality:0.8 security:0.0
python profile.py set-hosts workbuddy claude_code
python profile.py set-risk max_level=low require_license=true

# 3) 采集候选 → 推荐 → 生成清单
python collect.py
python recommend.py --out ../recommendation.json --top 12
python report.py --rec ../recommendation.json --out ../wash-report.md

# 4) 暴富猫播报（可选）
python notify.py --style lively
```

> GitHub API 未配置 token 时有速率限制；设置 `GITHUB_TOKEN` 或 `GH_TOKEN` 环境变量可提升额度并启用带时间戳的 stargazers 精确统计。

---

## 🛠 目录结构

```
wash/
├── README.md                   # 本说明
├── LICENSE                     # MIT 许可证
└── skill/                      # skill 本体（复制到 ~/.workbuddy/skills/wash）
    ├── SKILL.md                # skill 主指令（触发条件 / 工作流 / 安装流程）
    ├── scripts/
    │   ├── wash_lib.py         # 公共库：GitHub API、自动打标签、风险分级、偏好、推荐打分
    │   ├── collect.py          # 采集：GitHub 搜索 + /repos 核对 + Trending/HotSkills 增长近似
    │   ├── profile.py          # 偏好画像管理（领域/宿主/风险/频次/通知/已装/黑名单）
    │   ├── recommend.py        # 推荐引擎：加权打分 + 硬过滤 + 推荐理由
    │   ├── report.py           # 中文双榜单清单生成
    │   └── notify.py           # 暴富猫口吻播报文案生成
    ├── references/
    │   ├── taxonomy.md         # 标签分类法（category/domain/host/risk）
    │   ├── data_sources.md     # 数据源与字段说明
    │   └── installation.md     # 各类项目的安装与授权流程
    └── assets/
        └── report_template.md  # 清单模板
```

---

## ⚙️ 偏好配置速查

| 命令 | 作用 |
| --- | --- |
| `python profile.py show` | 查看当前偏好画像 |
| `python profile.py set-domains design_ui:0.9 security:0.0` | 设置领域权重（0-1） |
| `python profile.py set-hosts workbuddy claude_code` | 设置使用的宿主工具 |
| `python profile.py set-categories skill plugin mcp` | 设置偏好类别 |
| `python profile.py set-risk max_level=low require_license=true` | 设置风险底线 |
| `python profile.py set-topn 15` | 设置推荐条数 |
| `python profile.py add-installed owner/repo` | 标记已安装（下次不再推荐） |
| `python profile.py add-blocked owner/repo` | 加入黑名单 |
| `python profile.py set-schedule daily 09:00` | 设置更新频次 |
| `python profile.py set-notify enabled=true style=lively bot=暴富猫` | 设置播报 |

领域可选值：`design_ui`、`ppt_docs`、`coding_quality`、`security`、`data_viz`、`marketing`、`research`、`productivity`、`agent_framework`、`general`。
风险上限：`low` / `medium` / `high` / `critical`。

---

## 🔒 安全与风险提示

- WASH **默认只生成清单，不自动安装任何项目**；安装必须经你明确回复编号/名称。
- 推荐结果对高风险（联网脚本、需 API Key、license 不明、长期未更新）项目会在风险栏标注，并按你的 `max_level` 硬过滤。
- 采集过程只读取 GitHub 公开 API 与公开网页，不写入你的仓库、不上传隐私数据。
- 设置 `GITHUB_TOKEN` 时为本地环境变量，不会写入清单或上报。

---

## 📄 License

MIT — 详见 [LICENSE](LICENSE)。

---

## 🙏 说明

- 数据来源：GitHub REST API、GitHub Trending、HotSkills.dev。
- 「暴富猫」为 WorkBuddy 内置形象，播报经自动化任务消息通道呈现，无独立 API。
- 本项目由 WorkBuddy 生成并维护，欢迎 Issue / PR 改进分类法与推荐算法。
