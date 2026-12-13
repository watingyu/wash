#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WASH 采集器：从 GitHub API + GitHub Trending + HotSkills.dev 收集热门 agent/skill 候选。

用法：
  python collect.py                      # 采集并写入 ~/.workbuddy/wash/candidates.json
  python collect.py --out my.json        # 指定输出
  python collect.py --quick              # 少量查询（快速预览）
  python collect.py --no-web             # 仅 GitHub API，不联网抓榜单

数据真实性原则：
  - 总 stars 一律用 /repos/{owner}/{repo} 实时核对。
  - 无 GITHUB_TOKEN 时带时间戳 stargazers 接口返回 401，无法精确算 7 日新增；
    此时改用 GitHub Trending 官方周增 / HotSkills.dev 7 日增长率近似，
    写入 growth_7d_est 并在 growth_source 明确标注「估算」来源。
  - 若某来源不可达，跳过并在 stderr 说明，绝不编造数字。
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse

import wash_lib as W

SEARCH_QUERIES = [
    "claude skill in:name,description",
    "agent skills in:name,description",
    "awesome claude skills",
    "skills for claude code in:name,description",
    "mcp server in:name,description",
    "ai agent in:name,description stars:>1000",
    "cursor rules in:name,description",
    "topic:agent-skills",
    "topic:claude-code",
    "topic:mcp",
]

# 在 Web 榜单里出现但值得纳入的补充仓库（WASH 维护的白名单种子）
SEED_REPOS = [
    "mattpocock/skills", "obra/superpowers", "anthropics/skills",
    "stablyai/orca", "garrytan/gstack", "nettleweb/agents",
]


def _log(msg):
    print(msg, file=sys.stderr, flush=True)


def search_repos(queries, per_page=20, sleep=6.5):
    """按 stars 搜索候选仓库，返回 {full_name: repo}。search 限流 10/min，故 sleep。"""
    seen = {}
    for q in queries:
        try:
            path = ("/search/repositories?q=" + urllib.parse.quote(q) +
                    "&sort=stars&order=desc&per_page=%d" % per_page)
            data = W.gh_get(path)
            items = data.get("items", [])
            for it in items:
                full = it["full_name"]
                rec = {
                    "full_name": full,
                    "html_url": it["html_url"],
                    "description": it.get("description"),
                    "stars": it.get("stargazers_count"),
                    "language": it.get("language"),
                    "license": (it.get("license") or {}).get("spdx_id") if it.get("license") else None,
                    "pushed_at": it.get("pushed_at"),
                    "created_at": it.get("created_at"),
                    "topics": it.get("topics", []),
                    "fork": it.get("fork", False),
                }
                if full not in seen or (rec["stars"] or 0) > (seen[full]["stars"] or 0):
                    seen[full] = rec
            _log("OK  [%2d] %s" % (len(items), q))
        except urllib.error.HTTPError as e:
            _log("ERR search %s: HTTP %d" % (q, e.code))
        except Exception as e:
            _log("ERR search %s: %s" % (q, e))
        time.sleep(sleep)
    return seen


def enrich_details(seen):
    """用 /repos 详情核对 stars/license/pushed_at，保证绝对值实时准确。core 60/h。"""
    for full in list(seen.keys()):
        try:
            d = W.gh_get("/repos/" + full)
            seen[full].update({
                "stars": d.get("stargazers_count", seen[full].get("stars")),
                "license": (d.get("license") or {}).get("spdx_id") if d.get("license") else None,
                "pushed_at": d.get("pushed_at"),
                "description": d.get("description") or seen[full].get("description"),
                "topics": d.get("topics") or seen[full].get("topics", []),
                "homepage": d.get("homepage"),
            })
        except urllib.error.HTTPError as e:
            if e.code == 404:
                _log("DROP 404: %s" % full)
                seen.pop(full, None)
                continue
            _log("WARN detail %s: HTTP %d (保留搜索值)" % (full, e.code))
        except Exception as e:
            _log("WARN detail %s: %s (保留搜索值)" % (full, e))
    return seen


def parse_trending_weekly():
    """解析 GitHub Trending 周榜的 'N stars this week'，返回 {full_name: (num, total)}。"""
    out = {}
    try:
        html = W.fetch_url("https://github.com/trending?since=weekly")
    except Exception as e:
        _log("WARN Trending 不可达: %s" % e)
        return out
    # 形如 <h2 ...> owner / repo ... </h2> ... N stars this week
    for m in re.finditer(r'href="/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)"', html):
        owner, repo = m.group(1), m.group(2)
        full = "%s/%s" % (owner, repo)
        if full in out:
            continue
        tail = html[m.end():m.end() + 4000]
        wm = re.search(r'([\d,]+)\s+stars this week', tail)
        if wm:
            out[full] = int(wm.group(1).replace(",", ""))
    _log("Trending weekly: %d repos" % len(out))
    return out


def parse_hotskills():
    """解析 HotSkills.dev 的 7 日增长率，返回 {full_name: pct(float)}。"""
    out = {}
    try:
        html = W.fetch_url("https://hotskills.dev/")
    except Exception as e:
        _log("WARN HotSkills 不可达: %s" % e)
        return out
    text = re.sub(r'<[^>]+>', ' ', html)
    text = re.sub(r'\s+', ' ', text)
    # 形如 owner/repo ... +11.6%
    for m in re.finditer(r'([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)', text):
        full = m.group(1) + "/" + m.group(2)
        tail = text[m.end():m.end() + 120]
        pm = re.search(r'\+\s*([\d.]+)\s*%', tail)
        if pm and full not in out:
            out[full] = float(pm.group(1))
    _log("HotSkills growth: %d repos" % len(out))
    return out


def apply_growth(seen, trending, hotskills):
    """把增长估算写回候选：优先 Trending 绝对周增，其次 HotSkills 增长率折算。"""
    for full, r in seen.items():
        if full in trending:
            r["growth_7d_est"] = trending[full]
            r["growth_source"] = "GitHub Trending 官方周增（近似）"
            r["list_source"] = "trending"
        elif full in hotskills:
            pct = hotskills[full]
            stars = r.get("stars") or 0
            # 由增长率反推增量：new = old*(1+pct)，est = stars - stars/(1+pct)
            est = int(round(stars * pct / (1 + pct))) if pct > 0 else 0
            r["growth_7d_est"] = est
            r["growth_source"] = "HotSkills.dev %+.1f%% 折算（估算）" % pct
            r["list_source"] = "hotskills"
        else:
            r["growth_7d_est"] = None
            r["growth_source"] = "第三方榜单未收录（数据缺失）"
    return seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(W.CANDIDATES_PATH))
    ap.add_argument("--quick", action="store_true", help="只用 4 个查询快速预览")
    ap.add_argument("--no-web", action="store_true", help="不抓 Trending/HotSkills")
    args = ap.parse_args()

    _log("token: %s" % ("YES (可精确统计 7 日新增)" if W.has_token() else "NO (带时间戳 stargazers 将 401，增长用估算)"))
    queries = SEARCH_QUERIES[:4] if args.quick else SEARCH_QUERIES
    seen = search_repos(queries)
    _log("搜索得到 %d 个候选，开始核对详情..." % len(seen))
    seen = enrich_details(seen)

    # 补充种子仓库（若搜索未覆盖）
    for full in SEED_REPOS:
        if full in seen:
            continue
        try:
            d = W.gh_get("/repos/" + full)
            seen[full] = {
                "full_name": full, "html_url": d["html_url"],
                "description": d.get("description"), "stars": d.get("stargazers_count"),
                "language": d.get("language"),
                "license": (d.get("license") or {}).get("spdx_id") if d.get("license") else None,
                "pushed_at": d.get("pushed_at"), "created_at": d.get("created_at"),
                "topics": d.get("topics", []), "fork": d.get("fork", False),
            }
            _log("SEED %s" % full)
        except Exception as e:
            _log("WARN seed %s: %s" % (full, e))

    trending, hotskills = {}, {}
    if not args.no_web:
        trending = parse_trending_weekly()
        hotskills = parse_hotskills()
    seen = apply_growth(seen, trending, hotskills)

    # 过滤 fork，按 stars 排序
    cands = [r for r in seen.values() if not r.get("fork")]
    cands.sort(key=lambda x: -(x.get("stars") or 0))

    W.ensure_data_dir()
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"collected_at": W.now_iso(), "count": len(cands),
                   "has_token": W.has_token(), "repos": cands}, f, ensure_ascii=False, indent=2)
    _log("已保存 %d 个候选 -> %s" % (len(cands), args.out))
    for r in cands[:10]:
        _log("  %8d  %-55s %s" % (r["stars"], r["full_name"], r.get("growth_source")))


if __name__ == "__main__":
    main()
