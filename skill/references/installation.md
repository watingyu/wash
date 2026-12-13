# WASH 安装流程与确认规范

## 铁律：绝不自行安装

WASH 只生成候选清单。**只有用户在对话中明确回复要安装的编号或名称后，才执行安装。** 用户回复前不得安装任何项目。

## 解析用户回复

用户可能回复："装 2 3"、"安装 1、5"、"第 4 个"、"装 ppt-master" 等。需要把编号/名称映射到最近一次推荐清单（`~/.workbuddy/wash/recommendation.json` 的 `recommended` 数组，按清单里显示的编号）。映射有歧义时先向用户确认，不要猜测安装。

## 按类别走安装路径

### 1. WorkBuddy 技能市场中的技能
用市场安装能力（`search_and_install_skills` / 市场安装工具）安装。

### 2. GitHub skill 仓库（category: skill / skill_collection / ruleset / plugin）
1. 首选：`npx skills add <owner/repo>`。
2. 若 `npx skills add` 因网络问题失败（如 git clone github.com:443 失败），降级方案：
   - 从 `https://codeload.github.com/<owner>/<repo>/zipball/main`（或 master）下载 zip；
   - 解压，找到含 `SKILL.md` 的技能目录；
   - 复制到 `C:\Users\Administrator\.workbuddy\skills\<name>\`；
   - 检查清单生成脚本等完整性守卫（若有）是否通过。
3. 安装后把 `owner/repo` 追加到已安装记录：`python profile.py add-installed <owner/repo>`。

### 3. Agent / connector / expert 类
不自动安装。先向用户说明：
- 安装方式（pip / npm / 桌面应用 / 平台连接器授权）；
- 所需授权范围（模型 API Key、shell/文件权限、远程控制、聊天平台接入等）；
- 费用来源；
得到用户明确同意后再操作。涉及第三方服务登录/授权的，引导用户自行完成授权步骤。

### 4. MCP server
说明配置方式（通常是把 server 配置写入 `~/.workbuddy/mcp.json` 的 `mcpServers`），核对官方提供的 command/args/env；需要凭据而用户未提供时先索要。写配置后告知用户需在连接器管理页信任该 server 才生效。

## 风险分级对应的额外确认

| 风险级别 | 安装前动作 |
|---|---|
| low | 可直接按上述路径安装 |
| medium | 提示含脚本/联网/Key 等约束，用户确认后安装 |
| high | 明确说明漏洞挖掘/安全审计用途边界，要求用户确认授权目标 |
| critical | 强提示：真实攻击能力 / 逆向 / Docker socket，仅在授权渗透测试场景安装；普通用户默认劝退 |

## 安装后收尾

1. 更新已安装记录（避免下次重复推荐）。
2. 简要告知用户安装结果、加载路径、使用触发方式。
3. 若安装失败，如实报告失败阶段与原因，不谎报成功。
