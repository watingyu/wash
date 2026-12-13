#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WASH 公共库：GitHub 采集、自动打标签、风险分级、偏好画像、推荐打分。

仅使用 Python 标准库，保证在任意环境可直接运行。
其它脚本 (collect.py / recommend.py / profile.py / report.py) 复用本模块。

数据目录：~/.workbuddy/wash/   （与 skill 本体分离，避免 skill 更新时丢失用户数据）
  - preference.json   用户偏好画像
  - candidates.json   最近一次采集的候选池
  - installed.json    已安装记录（由用户安装行为追加）
"""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# --------------------------------------------------------------------------
# 路径常量
# --------------------------------------------------------------------------
DATA_DIR = Path.home() / ".workbuddy" / "wash"
PROFILE_PATH = DATA_DIR / "preference.json"
CANDIDATES_PATH = DATA_DIR / "candidates.json"
INSTALLED_PATH = DATA_DIR / "installed.json"

GITHUB_API = "https://api.github.com"
UA = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "wash-skill",
    "X-GitHub-Api-Version": "2022-11-28",
}

# --------------------------------------------------------------------------
# 标签分类法（关键词 -> 标签）。references/taxonomy.md 有完整说明。
# --------------------------------------------------------------------------
DOMAIN_KEYWORDS = {
    "design_ui": ["design", "ui", "ux", "frontend", "css", "aesthetic", "brand",
                  "website", "tailwind", "web design", "interface", "设计", "前端", "审美"],
    "ppt_docs": ["ppt", "pptx", "presentation", "slide", "docx", "pdf", "xlsx",
                 "document", "office", "演示", "幻灯片", "文档", "汇报"],
    "coding_quality": ["tdd", "code review", "refactor", "debug", "testing", "test",
                       "engineering", "methodology", "best practice", "karpathy",
                       "代码质量", "重构", "工程"],
    "security": ["security", "red team", "pentest", "vulnerability", "exploit",
                 "hacking", "reverse", "bug bounty", "audit", "malware", "c2",
                 "安全", "渗透", "逆向", "漏洞"],
    "data_viz": ["diagram", "chart", "graph", "visualization", "architecture",
                 "data", "analytics", "plot", "excalidraw", "图表", "可视化"],
    "marketing": ["marketing", "seo", "copywriting", "growth", "content", "ads",
                  "营销", "文案", "增长"],
    "research": ["research", "academic", "scientific", "paper", "scholar", "science",
                 "科研", "学术", "论文"],
    "productivity": ["memory", "context", "planning", "workflow", "orchestration",
                     "harness", "automation", "productivity", "agent manager",
                     "记忆", "规划", "编排", "效率"],
    "agent_framework": ["agent framework", "multi-agent", "swarm", "agent harness",
                        "agentic", "agent skills", "编排", "多智能体"],
}

CATEGORY_KEYWORDS = [
    ("mcp", ["mcp", "model context protocol"]),
    ("ruleset", ["rules", "guidelines", "checklist", "instructions", "cursorrules",
                 "design.md", "awesome-copilot", "规范", "规则集"]),
    ("plugin", ["plugin", "插件"]),
    ("app", ["desktop", " app", "gui", "studio", "dashboard", "桌面", "应用"]),
    ("cli", ["cli", "command-line", "命令行"]),
    ("skill_collection", ["skills", "awesome", "collection", "技能集", "合集"]),
    ("agent", ["agent", "assistant", "bot", "智能体"]),
    ("framework", ["framework", "框架"]),
    ("skill", ["skill", "技能"]),
]

HOST_KEYWORDS = {
    "claude_code": ["claude code", "claude-code", "claude_code"],
    "workbuddy": ["workbuddy", "work buddy"],
    "cursor": ["cursor"],
    "codex": ["codex", "openai"],
    "gemini_cli": ["gemini"],
    "copilot": ["copilot", "github copilot"],
    "generic_agent": [],  # 兜底：支持 SKILL.md / 通用 agent
}

GENERIC_HOST_TERMS = ["skill.md", "agent skills", "agentskills.io", "any agent",
                      "coding agent", "支持 skill"]

# 风险分级：从文本中找关键词。级别 low < medium < high < critical
RISK_KEYWORDS = {
    "critical": ["red team", "autonomous hacking", "attack chain", "exploit",
                 "c2", "post-exploit", "reverse engineering", "渗透测试", "攻击链"],
    "high": ["vulnerability", "bug bounty", "pentest", "security", "privilege escalation",
             "漏洞挖掘", "红队", "安全审计"],
    "medium": ["shell", "api key", "remote", "docker", "proxy", "脚本", "联网", "远程控制"],
}
RISK_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}

NO_LICENSE = {"none", "noassertion", "unlicense", ""}


# --------------------------------------------------------------------------
# 通用工具
# --------------------------------------------------------------------------
def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def ensure_data_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def gh_get(path, timeout=25, token=None):
    """调用 GitHub API。返回 dict；HTTP 错误抛 urllib.error.HTTPError。"""
    headers = dict(UA)
    tok = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(GITHUB_API + path, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def has_token():
    return bool(os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN"))


def fetch_url(url, timeout=25):
    """抓取网页 HTML 文本（用于 Trending / HotSkills 解析）。"""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (wash-skill)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="ignore")

def _text_of(repo):
    parts = [repo.get("full_name") or "", (repo.get("description") or "")]
    parts += list(repo.get("topics") or [])
    parts += list(repo.get("_readme_hint") or [])
    return " ".join(parts).lower()


def _contains(text, keywords):
    return any(k in text for k in keywords)


# --------------------------------------------------------------------------
# 自动打标签
# --------------------------------------------------------------------------
def classify(repo):
    """根据仓库信息自动打标签，返回带 _tags 的新 dict（不修改入参）。"""
    r = dict(repo)
    text = _text_of(repo)

    # 领域：取命中关键词最多的前 2 个；分数用命中词数
    domain_scores = {}
    for dom, kws in DOMAIN_KEYWORDS.items():
        hits = sum(1 for k in kws if k in text)
        if hits:
            domain_scores[dom] = hits
    domains = sorted(domain_scores, key=domain_scores.get, reverse=True)[:2]
    if not domains:
        domains = ["general"]

    # 类别：按优先级第一个命中
    category = "skill"
    for cat, kws in CATEGORY_KEYWORDS:
        if _contains(text, kws):
            category = cat
            break

    # 宿主
    hosts = [h for h, kws in HOST_KEYWORDS.items() if kws and _contains(text, kws)]
    if not hosts:
        hosts = ["generic_agent"]

    # 风险等级
    risk = "low"
    for lvl in ["critical", "high", "medium"]:
        if _contains(text, RISK_KEYWORDS[lvl]):
            risk = lvl
            break

    lic = (repo.get("license") or "")
    lic_l = str(lic).lower().strip()
    license_ok = lic_l not in NO_LICENSE

    flags = {
        "requires_api_key": "api key" in text or "api_key" in text,
        "requires_network": "network" in text or "联网" in text or "api" in text,
        "has_scripts": (repo.get("language") or "").lower() in
                       {"python", "javascript", "typescript", "shell", "go", "rust"}
                       or category in {"app", "cli", "framework", "mcp"},
        "license_ok": license_ok,
    }

    r["_tags"] = {
        "domains": domains,
        "category": category,
        "hosts": hosts,
        "risk": risk,
        "flags": flags,
    }
    return r


# --------------------------------------------------------------------------
# 偏好画像
# --------------------------------------------------------------------------
def default_profile():
    """返回默认偏好画像（保守、通用）。首次使用时可据此向用户确认。"""
    return {
        "version": 1,
        "updated_at": now_iso(),
        "domains": {
            "design_ui": 0.5, "ppt_docs": 0.5, "coding_quality": 0.8,
            "security": 0.0, "data_viz": 0.4, "marketing": 0.0,
            "research": 0.0, "productivity": 0.6, "agent_framework": 0.5,
            "general": 0.3,
        },
        "hosts": ["workbuddy", "claude_code", "cursor", "generic_agent"],
        "categories": ["skill", "skill_collection", "plugin", "mcp", "ruleset"],
        "risk": {
            "max_level": "medium",      # low/medium/high/critical
            "allow_network": True,
            "allow_scripts": True,
            "require_license": False,
            "allow_api_key": True,
        },
        "weights": {
            "domain": 0.35,
            "category": 0.15,
            "host": 0.15,
            "hotness": 0.20,
            "risk_fit": 0.15,
        },
        "top_n": 12,
        "installed": [],   # 已安装仓库 full_name，推荐时过滤
        "blocked": [],     # 用户明确不想装的仓库 full_name
        "notes": "",
        # 更新计划：由 WorkBuddy automation 驱动，此字段记录用户意图，
        # 便于 skill 在对话里读回并解释当前节奏；真正的调度在 automation 端。
        "schedule": {
            "enabled": True,
            "frequency": "daily",     # daily / weekdays / weekly / every_n_days / off
            "time": "09:00",          # GMT+8 24h
            "weekdays": ["MO"],       # weekly 时生效
            "every_n_days": 3,        # every_n_days 时生效
            "automation_id": "",      # 由 automation_update 创建后回填
        },
        # 通知联动：暴富猫是 WorkBuddy 内置形象，其"发消息"即由自动化任务
        # 产出的播报消息（send_automation_result / 会话消息）呈现。
        "notify": {
            "enabled": True,
            "bot": "暴富猫",           # 播报署名/形象
            "style": "lively",        # lively / concise / formal
            "include_top": 3,         # 播报里点名的推荐数量
            "include_surge": True,    # 是否播报本周激增冠军
            "only_if_new": False,     # 仅当出现新推荐时才播报
        },
    }

def load_profile(path=None):
    p = Path(path) if path else PROFILE_PATH
    if not p.exists():
        return default_profile()
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)
    # 与默认画像合并，兼容字段缺失
    base = default_profile()
    for k, v in base.items():
        data.setdefault(k, v)
    return data

def save_profile(profile, path=None):
    ensure_data_dir()
    p = Path(path) if path else PROFILE_PATH
    profile["updated_at"] = now_iso()
    with open(p, "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)
    return p

def load_installed():
    ensure_data_dir()
    if not INSTALLED_PATH.exists():
        return []
    with open(INSTALLED_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def append_installed(full_names):
    ensure_data_dir()
    cur = load_installed()
    for name in full_names:
        if name not in cur:
            cur.append(name)
    with open(INSTALLED_PATH, "w", encoding="utf-8") as f:
        json.dump(cur, f, ensure_ascii=False, indent=2)
    return cur


# --------------------------------------------------------------------------
# 推荐打分引擎（核心）
# --------------------------------------------------------------------------
def _norm(value, lo, hi):
    if hi <= lo:
        return 0.0
    return max(0.0, min(1.0, (value - lo) / (hi - lo)))

def score_repo(repo, profile, max_stars=1, max_growth=1):
    """对单个候选项目按偏好打分，返回 (score, reasons, risk_note)。"""
    tags = repo.get("_tags") or classify(repo)["_tags"]
    doms = tags["domains"]
    cat = tags["category"]
    hosts = tags["hosts"]
    risk = tags["risk"]
    flags = tags["flags"]

    w = profile["weights"]

    # 1) 领域匹配：取各领域偏好的最大值，并记录贡献最高分的领域
    best_dom = max(doms, key=lambda d: profile["domains"].get(d, 0.0)) if doms else "general"
    domain_score = profile["domains"].get(best_dom, 0.0)

    # 2) 类别匹配
    category_score = 1.0 if cat in profile["categories"] else 0.3

    # 3) 宿主匹配：generic 视为 0.7，交集 1.0，否则 0.15
    user_hosts = set(profile["hosts"])
    if hosts == ["generic_agent"]:
        host_score = 0.7
    elif user_hosts & set(hosts):
        host_score = 1.0
    else:
        host_score = 0.15

    # 4) 热度：stars 归一化 + 近7日增长归一化，各占一半
    stars = repo.get("stars") or 0
    growth = repo.get("growth_7d_est") or 0
    hotness_score = 0.5 * _norm(stars, 0, max_stars) + 0.5 * _norm(growth, 0, max_growth)

    # 5) 风险契合：先判定是否满足硬约束
    rcfg = profile["risk"]
    max_lvl = RISK_ORDER.get(rcfg.get("max_level", "medium"), 1)
    hard_fail = []
    if RISK_ORDER.get(risk, 0) > max_lvl:
        hard_fail.append(f"风险等级 {risk} 超过上限 {rcfg.get('max_level')}")
    if flags["requires_api_key"] and not rcfg.get("allow_api_key", True):
        hard_fail.append("需要 API Key")
    if flags["requires_network"] and not rcfg.get("allow_network", True):
        hard_fail.append("需要联网")
    if flags["has_scripts"] and not rcfg.get("allow_scripts", True):
        hard_fail.append("含脚本")
    if rcfg.get("require_license") and not flags["license_ok"]:
        hard_fail.append("license 不明")

    risk_fit = 0.0 if hard_fail else (1.0 if risk in {"low", "medium"} else 0.7)

    score = (w["domain"] * domain_score + w["category"] * category_score +
             w["host"] * host_score + w["hotness"] * hotness_score +
             w["risk_fit"] * risk_fit)

    # 推荐理由
    reasons = []
    if domain_score >= 0.5:
        reasons.append(f"契合你偏好的「{best_dom}」领域")
    if category_score == 1.0:
        reasons.append(f"类型 {cat} 在你的偏好内")
    if host_score == 1.0:
        reasons.append("支持你使用的宿主工具")
    if growth and growth >= max_growth * 0.3:
        reasons.append(f"近 7 天增长约 +{growth:,}（热度高）")
    if not reasons:
        reasons.append("综合匹配度一般，供参考")

    risk_note = ""
    if hard_fail:
        risk_note = "不满足偏好约束（" + "、".join(hard_fail) + "）"
    elif risk in {"high", "critical"}:
        risk_note = f"高风险类别：{risk}，安装前需确认授权"

    return round(score, 4), reasons, risk_note, hard_fail

def recommend(candidates, profile=None, top_n=None, include_blocked=False):
    """对候选池打分排序，返回推荐结果列表。硬失败/已装/黑名单默认过滤。"""
    profile = profile or load_profile()
    top_n = top_n or profile.get("top_n", 12)

    installed = set(load_installed()) | set(profile.get("installed", []))
    blocked = set(profile.get("blocked", []))

    cands = [classify(r) for r in candidates]
    max_stars = max((r.get("stars") or 0) for r in cands) or 1
    max_growth = max((r.get("growth_7d_est") or 0) for r in cands) or 1

    results = []
    for r in cands:
        full = r.get("full_name")
        sc, reasons, risk_note, hard_fail = score_repo(r, profile, max_stars, max_growth)
        item = {
            "full_name": full,
            "html_url": r.get("html_url") or f"https://github.com/{full}",
            "description": r.get("description"),
            "stars": r.get("stars"),
            "growth_7d_est": r.get("growth_7d_est"),
            "growth_source": r.get("growth_source", "未知"),
            "category": r["_tags"]["category"],
            "domains": r["_tags"]["domains"],
            "hosts": r["_tags"]["hosts"],
            "risk": r["_tags"]["risk"],
            "flags": r["_tags"]["flags"],
            "license": r.get("license"),
            "pushed_at": r.get("pushed_at"),
            "language": r.get("language"),
            "score": sc,
            "reasons": reasons,
            "risk_note": risk_note,
            "match": not bool(hard_fail),
            "installed": full in installed,
            "blocked": full in blocked,
            "list_source": r.get("list_source", ""),
        }
        if full in blocked and not include_blocked:
            continue
        if full in installed:
            item["match"] = False
            item["risk_note"] = (item["risk_note"] + "；已安装，跳过").strip("；")
        results.append(item)

    results.sort(key=lambda x: (x["match"], x["score"]), reverse=True)
    matched = [r for r in results if r["match"] and not r["installed"]]
    return {
        "generated_at": now_iso(),
        "profile_updated_at": profile.get("updated_at"),
        "total_candidates": len(results),
        "recommended": matched[:top_n],
        "excluded": [r for r in results if not r["match"] or r["installed"]],
    }
