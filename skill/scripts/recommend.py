#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WASH 推荐引擎 CLI：读取候选池 + 偏好画像，输出个性化推荐。

用法：
  python recommend.py                        # 用默认候选池+画像，输出到 stdout
  python recommend.py --out rec.json         # 保存结果
  python recommend.py --top 8                # 覆盖推荐数量
  python recommend.py --candidates my.json   # 指定候选池
  python recommend.py --profile myprofile.json
  python recommend.py --quiet                # 只输出 JSON，无 stderr 进度
"""

import argparse
import json
import sys

import wash_lib as W


def load_candidates(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        return data.get("repos", [])
    return data


def brief(recs, top_n):
    lines = ["=== WASH 个性化推荐（基于你的偏好画像）===",
             "候选 %d 个，符合约束并推荐 %d 个\n" % (
                 recs["total_candidates"], len(recs["recommended"]))]
    for i, r in enumerate(recs["recommended"][:top_n], 1):
        lines.append("%2d. [%.3f] %s" % (i, r["score"], r["full_name"]))
        lines.append("    类型=%s 领域=%s 风险=%s stars=%s 7d≈%s (%s)" % (
            r["category"], "/".join(r["domains"]), r["risk"],
            f"{r['stars']:,}" if r["stars"] else "?",
            f"+{r['growth_7d_est']:,}" if r.get("growth_7d_est") else "缺失",
            r["growth_source"]))
        lines.append("    推荐理由：%s" % "; ".join(r["reasons"]))
    ex = recs.get("excluded", [])
    if ex:
        lines.append("\n[已过滤 %d 个]" % len(ex))
        for r in ex[:8]:
            lines.append("  - %s: %s" % (r["full_name"], r["risk_note"] or "已安装/不匹配"))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", default=str(W.CANDIDATES_PATH))
    ap.add_argument("--profile", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--top", type=int, default=None)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    def log(m):
        if not args.quiet:
            print(m, file=sys.stderr, flush=True)

    try:
        cands = load_candidates(args.candidates)
    except FileNotFoundError:
        log("候选池不存在：%s，请先运行 collect.py" % args.candidates)
        cands = []
    profile = W.load_profile(args.profile)
    result = W.recommend(cands, profile, top_n=args.top)

    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(payload)
        log("推荐结果已保存：%s" % args.out)
    if not args.quiet:
        print(brief(result, args.top or profile.get("top_n", 12)))
    else:
        print(payload)


if __name__ == "__main__":
    main()
