#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WASH 清单生成器：把推荐结果渲染为中文 Markdown 表格清单。

用法：
  python report.py --rec rec.json --out wash_report.md
  python report.py --rec rec.json                      # 输出到 stdout

生成内容遵循清单规范：双分区（总收藏榜 / 近一周激增榜）、字段完整、
标注数据估算来源、附优先安装建议与确认话术。
"""

import argparse
import json
import sys

import wash_lib as W

RISK_LABEL = {"low": "低", "medium": "中", "high": "高", "critical": "极高"}
CATEGORY_LABEL = {
    "skill": "Skill", "skill_collection": "Skill 集合", "agent": "Agent",
    "plugin": "插件", "mcp": "MCP", "ruleset": "规则集", "app": "应用",
    "framework": "框架", "cli": "CLI",
}


def fmt_stars(n):
    return f"{n:,}" if n else "—"


def fmt_growth(r):
    g = r.get("growth_7d_est")
    if not g:
        return "缺失"
    src = r.get("growth_source", "")
    tag = "估算" if ("估算" in src or "近似" in src) else ""
    return f"≈ +{g:,}" + (f"（{tag}：{src}）" if src else "")


def row_line(i, r, include_reason=True):
    cat = CATEGORY_LABEL.get(r["category"], r["category"])
    hosts = "/".join(r["hosts"])
    reason = ""
    if include_reason:
        reason = "<br>**推荐理由**：" + "；".join(r["reasons"])
    lic = r.get("license") or "未标注"
    pushed = (r.get("pushed_at") or "")[:10] or "未知"
    req = []
    f = r.get("flags", {})
    if f.get("requires_api_key"):
        req.append("需 API Key")
    if f.get("requires_network"):
        req.append("需联网")
    if f.get("has_scripts"):
        req.append("含脚本")
    req_s = "、".join(req) if req else "无特殊要求"
    risk_note = r.get("risk_note") or ""
    return "| {i} | [{name}]({url}) | {desc} | {cat} | {hosts}；{req} | {stars} | {growth} | {risknote} | 提交 {pushed}；license {lic} | {risk}{reason} |".format(
        i=i, name=r["full_name"], url=r["html_url"],
        desc=(r.get("description") or "—").replace("|", "/").replace("\n", " "),
        cat=cat, hosts=hosts, req=req_s, stars=fmt_stars(r.get("stars")),
        growth=fmt_growth(r), risknote=r.get("risk_note") or "—",
        pushed=pushed, lic=lic,
        risk=RISK_LABEL.get(r.get("risk"), r.get("risk")), reason=reason)


HEADER = ("| # | 名称 / 仓库 | 功能（一句话） | 类别 | 运行要求 | 总 stars | "
          "近 7 天新增 | 风险提示 | 维护状态 | 匹配与推荐理由 |\n"
          "|---|---|---|---|---|---|---|---|---|---|")


def build_report(recs):
    rec = recs.get("recommended", [])
    # 分两区：总收藏榜按 stars，一周激增榜按增长
    by_stars = sorted(rec, key=lambda x: -(x.get("stars") or 0))[:15]
    by_growth = sorted([r for r in rec if r.get("growth_7d_est")],
                       key=lambda x: -x["growth_7d_est"])[:15]

    L = ["# WASH 热门 Agent / Skill 个性化清单", ""]
    L.append("> 生成时间：%s ｜ 数据来源：GitHub API + GitHub Trending + HotSkills.dev" % recs.get("generated_at"))
    L.append("> 画像更新时间：%s ｜ 候选 %d 个，符合偏好 %d 个" % (
        recs.get("profile_updated_at"), recs.get("total_candidates"), len(rec)))
    L.append("")
    L.append("> **数据说明**：总 stars 经 GitHub API 实时核对；无 token 时带时间戳 stargazers 接口返回 401，"
             "近 7 日新增改用 GitHub Trending 官方周增或 HotSkills.dev 增长率折算，**均为估算**并标注来源，"
             "未编造数据。本清单**仅为候选，未安装任何项目**。")
    L.append("")

    L.append("## 一、总收藏榜（按 stars，Top %d）" % len(by_stars))
    L.append(HEADER)
    for i, r in enumerate(by_stars, 1):
        L.append(row_line(i, r))
    L.append("")

    L.append("## 二、近一周激增榜（按 7 日新增估算，Top %d）" % len(by_growth))
    L.append(HEADER)
    for i, r in enumerate(by_growth, len(by_stars) + 1):
        L.append(row_line(i, r))
    L.append("")

    L.append("## 三、优先安装建议")
    top3 = rec[:3]
    if top3:
        names = "、".join("`%d %s`" % (i, r["full_name"]) for i, r in enumerate(top3, 1))
        L.append("1. **最匹配你偏好的首选**：%s。这三项与你的领域/宿主/风险约束契合度最高。" % names)
    L.append("2. **低风险通用项优先**：风险等级为「低」且无需 API Key 的 skill / 规则集可直接安装。")
    L.append("3. **高风险项先确认授权**：标为「高 / 极高」的项目（安全、红队、逆向、含 shell/Docker）需你明确授权后再装。")
    L.append("4. **应用 / Agent 本体类**：涉及桌面应用、远程控制、模型 Key 的，安装前需确认授权方式与费用来源。")
    L.append("")
    L.append("> **请回复要安装的编号（如 1、3），我收到确认后会自动安装。**")
    L.append("> GitHub skill 仓库用 `npx skills add <owner/repo>` 安装并复制到 "
             "`C:\\Users\\Administrator\\.workbuddy\\skills\\<name>`；"
             "agent / connector / expert 类先说明授权需求，得到同意后再操作。")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", default=str(W.DATA_DIR / "recommendation.json"))
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    with open(args.rec, "r", encoding="utf-8") as f:
        recs = json.load(f)
    text = build_report(recs)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        print("清单已生成：%s" % args.out, file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
