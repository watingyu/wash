# WASH 数据源与数据真实性规范

## 数据源

| 来源 | 用途 | 接口 / 地址 | 限流 |
|---|---|---|---|
| GitHub Search API | 按关键词 + stars 找候选 | `/search/repositories?sort=stars&order=desc` | 未认证 10 次/分钟 |
| GitHub Repo API | 实时核对 stars / license / pushed_at | `/repos/{owner}/{repo}` | 未认证 60 次/小时 |
| GitHub stargazers（带时间戳） | 精确统计近 7 日新增 star | `/repos/{o}/{r}/stargazers` + `Accept: application/vnd.github.star+json` | **需认证，未认证返回 401** |
| GitHub Trending 周榜 | 近 7 日新增 star 近似 | `https://github.com/trending?since=weekly` | 网页抓取 |
| HotSkills.dev | AI skill 7 日增长率近似 | `https://hotskills.dev/` | 网页抓取 |

## 采集流程（scripts/collect.py）

1. 用多组关键词搜索仓库，按 stars 排序，去重（取 star 高者）。关键词覆盖：claude skill、agent skills、awesome claude skills、mcp server、ai agent、cursor rules、topic:agent-skills、topic:claude-code、topic:mcp 等。
2. 用 `/repos/{owner}/{repo}` 逐个核对绝对 stars、license、最近提交时间；404 仓库剔除。
3. 补充白名单种子仓库（避免搜索关键词遗漏热门项）。
4. 抓取 Trending 周榜的 "N stars this week" 与 HotSkills 的 7 日增长率，写入 `growth_7d_est`。
5. 过滤 fork，按 stars 排序，写入 `candidates.json`。

## 7 日增长的真实性处理（关键）

- **有 `GITHUB_TOKEN` / `GH_TOKEN`**：可用带时间戳 stargazers 接口精确统计某仓库最近 7 天新增 star（翻页统计 `starred_at >= now-7d`）。目前脚本默认走估算路径；如需精确模式，可扩展 `collect.py` 的 `exact_growth()`。
- **无 token（当前环境）**：带时间戳接口返回 401，`collect.py` 自动降级：
  - 优先用 GitHub Trending 官方 "stars this week" 字段（记 `growth_source=GitHub Trending 官方周增（近似）`）；
  - 其次用 HotSkills.dev 增长率按公式 `est = stars * pct / (1 + pct)` 折算（记 `growth_source=HotSkills.dev +x.x% 折算（估算）`）；
  - 都没有则 `growth_7d_est=null`，`growth_source=第三方榜单未收录（数据缺失）`。
- **绝不允许编造** stars 或增长数字。所有估算都在清单里显式标注来源与"估算"字样。

## 反爬 / 不可达处理

- 任一网页来源不可达时，`collect.py` 在 stderr 打印 WARN 并跳过，不影响其它来源。
- Search API 触发 429 时记录错误并继续下一组查询；可通过增大 sleep 或提供 token 缓解。
- 详情页 HTTP 404 剔除；其它错误（如 403 限额）保留搜索阶段拿到的值并标注。

## 通知播报（notify.py / 暴富猫）

- 暴富猫是 WorkBuddy 内置形象，无独立 API/webhook。通知由自动化任务把 `notify.py` 生成的播报文案经 WorkBuddy 消息通道（`send_automation_result` / 对话消息）推送，以暴富猫署名呈现。
- `notify.py --json` 输出 `{bot, generated_at, style, skip, reason, text}`；`skip=true` 表示本次不播报（通知关闭或 only_if_new 命中）。
- 播报去重依赖 `~/.workbuddy/wash/notify_state.json` 保存的推荐列表指纹（MD5）；`--force` 可忽略去重。

## 字段说明（候选池每条记录）

```
full_name        owner/repo
html_url         GitHub 链接
description      一句话描述
stars            当前总 stars（API 核对）
license          SPDX ID 或 null
pushed_at        最近提交时间 ISO
language         主要语言
topics           topics 数组
growth_7d_est    近 7 日新增估算（int 或 null）
growth_source    增长数据来源/估算标注
list_source      trending / hotskills / ""
```
