#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WASH 通知播报生成器：把推荐结果渲染成「暴富猫」口吻的短消息。

暴富猫是 WorkBuddy 内置形象，它没有独立 API。所谓"由暴富猫发消息通知"，
在本 skill 里实现为：自动化任务运行 WASH 后，把本脚本生成的播报文案
交给 WorkBuddy 的消息通道（自动化 Overview 的 send_automation_result /
对话消息）呈现，并以暴富猫署名与语气输出。

用法：
  python notify.py                                  # 读默认推荐+画像，输出播报
  python notify.py --rec rec.json --profile pf.json
  python notify.py --style lively                   # 覆盖风格
  python notify.py --out notify.txt                 # 保存
  python notify.py --json                           # 输出结构化 JSON（含 text）

only_if_new=true 时，若没有任何"新"推荐（相对上次播报），输出 skip=true 的空播报。
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import wash_lib as W

STATE_PATH = W.DATA_DIR / "notify_state.json"


def load_rec(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _surge_line(recs):
    """找出近7日增长估算最高的推荐项，返回一行播报。"""
    cands = [r for r in recs if r.get("growth_7d_est")]
    if not cands:
        return None
    top = max(cands, key=lambda r: r["growth_7d_est"])
    return "%s（7 日约 +%s，%s）" % (
        top["full_name"], f"{top['growth_7d_est']:,}", top.get("growth_source", "估算"))


def build_text(recs, profile, style="lively"):
    nt = profile.get("notify", {})
    bot = nt.get("bot", "暴富猫")
    top_n = nt.get("include_top", 3)
    include_surge = nt.get("include_surge", True)
    recommended = recs.get("recommended", [])[:top_n]

    if style == "concise":
        head = "【%s·WASH 快报】今日为你匹配到 %d 个热门项目：" % (bot, len(recommended))
        lines = [head]
        for i, r in enumerate(recommended, 1):
            lines.append("%d. %s — %s" % (i, r["full_name"], r.get("description") or ""))
    elif style == "formal":
        head = "【WASH 个性化推荐 · %s播报】基于当前偏好画像，本次共筛选 %d 个匹配项。" % (bot, len(recommended))
        lines = [head]
        for i, r in enumerate(recommended, 1):
            lines.append("%d. %s（%s，%s stars，风险 %s）：%s" % (
                i, r["full_name"], r.get("category"), f"{r['stars']:,}" if r.get("stars") else "?",
                r.get("risk"), "；".join(r.get("reasons", []))))
    else:  # lively —— 暴富猫口吻
        head = "喵～！我是%s，今天的 GitHub 热榜新鲜出炉啦 🐾" % bot
        lines = [head, ""]
        if recommended:
            lines.append("按你的胃口，我挑了 %d 个最对味的：" % len(recommended))
            medals = ["🥇", "🥈", "🥉", "✅", "✅"]
            for i, r in enumerate(recommended):
                m = medals[i] if i < len(medals) else "•"
                reason = r.get("reasons", [])
                why = reason[0] if reason else "综合匹配度高"
                lines.append("%s **%s** — %s（%s）" % (m, r["full_name"], why, r.get("category")))
        else:
            lines.append("今天没有符合你偏好的新项目，先按兵不动～")
        if include_surge:
            surge = _surge_line(recs.get("recommended", []))
            if surge:
                lines.append("")
                lines.append("🔥 本周涨最猛：%s" % surge)
        lines.append("")
        lines.append("完整双榜单清单已生成，回复编号我就帮你装（安装前都会再跟你确认）。")

    # 风险提示兜底
    risky = [r for r in recommended if r.get("risk") in {"high", "critical"}]
    if risky:
        lines.append("⚠️ 注意：%s 属于高风险项，安装前需你明确授权。" %
                     "、".join(r["full_name"] for r in risky))
    return "\n".join(lines)


def state_fingerprint(recs):
    names = [r.get("full_name") for r in recs.get("recommended", [])]
    return hashlib.md5(("|".join(names)).encode("utf-8")).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", default=str(W.DATA_DIR / "recommendation.json"))
    ap.add_argument("--profile", default=None)
    ap.add_argument("--style", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", action="store_true", help="输出结构化 JSON")
    ap.add_argument("--force", action="store_true", help="忽略 only_if_new 强制播报")
    args = ap.parse_args()

    profile = W.load_profile(args.profile)
    nt = profile.get("notify", {})
    if not nt.get("enabled", True):
        result = {"bot": nt.get("bot", "暴富猫"), "skip": True, "reason": "通知已关闭", "text": ""}
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else "")
        return

    try:
        recs = load_rec(args.rec)
    except FileNotFoundError:
        result = {"bot": nt.get("bot", "暴富猫"), "skip": True,
                  "reason": "推荐结果不存在，请先运行 collect.py 与 recommend.py", "text": ""}
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else "")
        return

    style = args.style or nt.get("style", "lively")
    fp = state_fingerprint(recs)

    skip = False
    reason = ""
    if nt.get("only_if_new", False) and not args.force:
        prev = {}
        if STATE_PATH.exists():
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                prev = json.load(f)
        if prev.get("fingerprint") == fp:
            skip = True
            reason = "推荐列表与上次播报相同（only_if_new=true）"

    text = "" if skip else build_text(recs, profile, style)
    result = {"bot": nt.get("bot", "暴富猫"), "generated_at": W.now_iso(),
              "style": style, "skip": skip, "reason": reason, "text": text}

    if not skip:
        W.ensure_data_dir()
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump({"fingerprint": fp, "updated_at": W.now_iso()}, f, ensure_ascii=False, indent=2)

    payload = json.dumps(result, ensure_ascii=False, indent=2) if args.json else text
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(payload)
        print("播报文案已保存：%s" % args.out, file=sys.stderr)
    else:
        print(payload)


if __name__ == "__main__":
    main()
