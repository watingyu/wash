#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WASH 偏好画像管理：查看/初始化/更新用户偏好。

用法：
  python profile.py show                          # 查看当前偏好（人类可读）
  python profile.py init                          # 若不存在则创建默认画像
  python profile.py reset                         # 恢复默认画像
  python profile.py set-domains design_ui:0.9 coding_quality:0.8 security:0.0
  python profile.py set-hosts workbuddy claude_code
  python profile.py set-categories skill plugin mcp
  python profile.py set-risk max_level=low require_license=true allow_api_key=false
  python profile.py set-topn 15
  python profile.py add-installed mattpocock/skills obra/superpowers
  python profile.py add-blocked BitterSecurity/Decepticon
  python profile.py set-notes "主要做前端和 PPT，不装红队工具"
  python profile.py set-schedule daily 09:00                 # 每天 09:00
  python profile.py set-schedule weekdays 09:00              # 工作日 09:00
  python profile.py set-schedule weekly MO,WE,FR 09:00       # 每周一三五
  python profile.py set-schedule every_n_days 3 09:00        # 每 3 天
  python profile.py set-schedule off                         # 关闭自动更新
  python profile.py set-notify enabled=true style=lively include_top=3 bot=暴富猫
  python profile.py set-automation-id <id>                   # 回填自动化任务 ID
  python profile.py json                          # 输出 JSON（供程序读取）

领域可选值：design_ui, ppt_docs, coding_quality, security, data_viz,
           marketing, research, productivity, agent_framework, general
风险上限：low / medium / high / critical
"""

import argparse
import json
import re

import wash_lib as W


DOMAIN_KEYS = ["design_ui", "ppt_docs", "coding_quality", "security", "data_viz",
               "marketing", "research", "productivity", "agent_framework", "general"]


def pretty(profile):
    lines = ["=== WASH 用户偏好画像 ==="]
    lines.append("更新时间: %s" % profile.get("updated_at"))
    lines.append("\n[领域权重 0-1，越高越优先]")
    for d, v in profile["domains"].items():
        bar = "#" * int(round(v * 20))
        lines.append("  %-18s %.2f %s" % (d, v, bar))
    lines.append("\n[宿主工具]: %s" % ", ".join(profile["hosts"]))
    lines.append("[偏好类别]: %s" % ", ".join(profile["categories"]))
    rc = profile["risk"]
    lines.append("[风险约束]: 上限=%s, 允许联网=%s, 允许脚本=%s, 需要license=%s, 允许APIKey=%s" % (
        rc.get("max_level"), rc.get("allow_network"), rc.get("allow_scripts"),
        rc.get("require_license"), rc.get("allow_api_key")))
    lines.append("[推荐数量]: %s" % profile.get("top_n"))
    sc = profile.get("schedule", {})
    freq_label = {"daily": "每天", "weekdays": "工作日", "weekly": "每周",
                  "every_n_days": "每 N 天", "off": "关闭"}.get(sc.get("frequency"), sc.get("frequency"))
    sched = "%s %s" % (freq_label, sc.get("time", ""))
    if sc.get("frequency") == "weekly":
        sched += " (%s)" % ",".join(sc.get("weekdays", []))
    if sc.get("frequency") == "every_n_days":
        sched += " (每 %s 天)" % sc.get("every_n_days")
    if sc.get("automation_id"):
        sched += " [automation %s]" % sc["automation_id"]
    lines.append("[更新频次]: %s%s" % (sched, "" if sc.get("enabled", True) else "（已停用）"))
    nt = profile.get("notify", {})
    lines.append("[通知联动]: %s（bot=%s, style=%s, top=%s, 仅新推荐=%s）" % (
        "开启" if nt.get("enabled", True) else "关闭", nt.get("bot", "暴富猫"),
        nt.get("style", "lively"), nt.get("include_top", 3), nt.get("only_if_new", False)))
    lines.append("[已安装排除]: %s" % (", ".join(profile.get("installed", [])) or "无"))
    lines.append("[黑名单]: %s" % (", ".join(profile.get("blocked", [])) or "无"))
    if profile.get("notes"):
        lines.append("[备注]: %s" % profile["notes"])
    lines.append("\n文件: %s" % W.PROFILE_PATH)
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=[
        "show", "init", "reset", "json", "set-domains", "set-hosts", "set-categories",
        "set-risk", "set-topn", "add-installed", "add-blocked", "set-notes",
        "set-schedule", "set-notify", "set-automation-id"])
    ap.add_argument("values", nargs="*", help="参数值列表")
    args = ap.parse_args()

    if args.action == "json":
        print(json.dumps(W.load_profile(), ensure_ascii=False, indent=2))
        return

    if args.action == "init":
        if W.PROFILE_PATH.exists():
            print("画像已存在：%s（用 show 查看 / reset 重置）" % W.PROFILE_PATH)
        else:
            p = W.save_profile(W.default_profile())
            print("已创建默认画像：%s" % p)
        return

    if args.action == "reset":
        p = W.save_profile(W.default_profile())
        print("已恢复默认画像：%s" % p)
        return

    profile = W.load_profile()

    if args.action == "show":
        print(pretty(profile))
        return

    if args.action == "set-domains":
        for kv in args.values:
            if ":" not in kv:
                print("跳过无效项（应为 领域:权重）：%s" % kv)
                continue
            k, v = kv.split(":", 1)
            k = k.strip()
            if k not in DOMAIN_KEYS:
                print("跳过未知领域：%s（可选：%s）" % (k, ", ".join(DOMAIN_KEYS)))
                continue
            try:
                fv = max(0.0, min(1.0, float(v)))
            except ValueError:
                print("跳过无效权重：%s" % kv)
                continue
            profile["domains"][k] = fv
        W.save_profile(profile)
        print(pretty(profile))
        return

    if args.action == "set-hosts":
        profile["hosts"] = args.values or profile["hosts"]
        W.save_profile(profile)
        print("宿主已更新：%s" % ", ".join(profile["hosts"]))
        return

    if args.action == "set-categories":
        profile["categories"] = args.values or profile["categories"]
        W.save_profile(profile)
        print("类别已更新：%s" % ", ".join(profile["categories"]))
        return

    if args.action == "set-risk":
        rc = profile["risk"]
        for kv in args.values:
            if "=" not in kv:
                continue
            k, v = kv.split("=", 1)
            if k == "max_level":
                rc["max_level"] = v if v in {"low", "medium", "high", "critical"} else rc["max_level"]
            elif k in {"allow_network", "allow_scripts", "require_license", "allow_api_key"}:
                rc[k] = v.lower() in {"1", "true", "yes", "on"}
        W.save_profile(profile)
        print("风险约束已更新：%s" % json.dumps(rc, ensure_ascii=False))
        return

    if args.action == "set-topn":
        try:
            profile["top_n"] = max(1, int(args.values[0]))
        except (ValueError, IndexError):
            pass
        W.save_profile(profile)
        print("推荐数量：%s" % profile["top_n"])
        return

    if args.action == "add-installed":
        cur = set(profile.get("installed", [])) | set(W.load_installed())
        cur.update(args.values)
        profile["installed"] = sorted(cur)
        W.save_profile(profile)
        W.append_installed(args.values)
        print("已安装记录更新：%d 个" % len(profile["installed"]))
        return

    if args.action == "add-blocked":
        profile["blocked"] = sorted(set(profile.get("blocked", [])) | set(args.values))
        W.save_profile(profile)
        print("黑名单更新：%s" % ", ".join(profile["blocked"]))
        return

    if args.action == "set-notes":
        profile["notes"] = " ".join(args.values)
        W.save_profile(profile)
        print("备注已更新：%s" % profile["notes"])
        return

    if args.action == "set-schedule":
        sc = profile.setdefault("schedule", {})
        if not args.values:
            print(pretty(profile))
            return
        freq = args.values[0].lower()
        if freq == "off":
            sc["enabled"] = False
            sc["frequency"] = "off"
        else:
            sc["enabled"] = True
            valid = {"daily", "weekdays", "weekly", "every_n_days"}
            if freq not in valid:
                print("未知频次：%s（可选：%s / off）" % (freq, ", ".join(sorted(valid))))
                return
            sc["frequency"] = freq
            # 解析时间（最后一个 HH:MM 形式参数）
            times = [v for v in args.values[1:] if re.match(r'^\d{1,2}:\d{2}$', v)]
            if times:
                sc["time"] = times[0]
            if freq == "weekly" and len(args.values) >= 2:
                sc["weekdays"] = [x.strip().upper() for x in args.values[1].split(",") if x.strip()]
            if freq == "every_n_days":
                nums = [v for v in args.values[1:] if v.isdigit()]
                if nums:
                    sc["every_n_days"] = int(nums[0])
        W.save_profile(profile)
        print("更新频次已设置：%s" % sc)
        return

    if args.action == "set-notify":
        nt = profile.setdefault("notify", {})
        for kv in args.values:
            if "=" not in kv:
                continue
            k, v = kv.split("=", 1)
            if k == "enabled":
                nt["enabled"] = v.lower() in {"1", "true", "yes", "on"}
            elif k == "style":
                nt["style"] = v if v in {"lively", "concise", "formal"} else nt.get("style", "lively")
            elif k == "include_top":
                try:
                    nt["include_top"] = max(1, int(v))
                except ValueError:
                    pass
            elif k == "include_surge":
                nt["include_surge"] = v.lower() in {"1", "true", "yes", "on"}
            elif k == "only_if_new":
                nt["only_if_new"] = v.lower() in {"1", "true", "yes", "on"}
            elif k == "bot":
                nt["bot"] = v
        W.save_profile(profile)
        print("通知联动已设置：%s" % json.dumps(nt, ensure_ascii=False))
        return

    if args.action == "set-automation-id":
        sc = profile.setdefault("schedule", {})
        sc["automation_id"] = args.values[0] if args.values else ""
        W.save_profile(profile)
        print("自动化任务 ID：%s" % sc["automation_id"])
        return


if __name__ == "__main__":
    main()
