"""Render an offline progress snapshot using native HTML controls."""
from datetime import datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SKILLS = {"listening": "听力", "speaking": "口语", "reading": "阅读", "writing": "写作"}
STATES = {"missing": "待测", "not_met": "需补强", "provisional": "初次通过",
          "retention_verified": "延迟验证通过", "needs_review": "需复核"}
SYNC = {"verified": "已核验", "pending_sync": "待同步", "offline": "离线",
        "conflict": "有待合并的记录", "failed": "同步未完成", "synced": "已记录同步，待核验"}
MATERIALS = {"word": "生词", "phrase": "短语", "sentence": "重点句", "article": "文章", "error": "易错点"}


def safe(value):
    return escape(str(value), quote=True)


def number(value):
    return f"{value:g}" if value is not None else "待测"


def bar(value):
    if value is None:
        return "—"
    return f'<progress value="{value:g}" max="100"></progress> {value:g}%'


def table(headers, rows):
    head = "".join(f'<th scope="col">{safe(h)}</th>' for h in headers)
    # Cells are escaped at point of interpolation; a few contain generated progress elements.
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return "<table><thead><tr>" + head + "</tr></thead><tbody>" + body + "</tbody></table>"


def bullets(values):
    return "<ul>" + "".join(f"<li>{safe(v)}</li>" for v in values) + "</ul>"


def date(value, tz):
    if not value:
        return "待记录"
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return safe(moment.astimezone(ZoneInfo(tz)).strftime("%Y-%m-%d %H:%M %Z"))
    except (AttributeError, ValueError, TypeError, ZoneInfoNotFoundError):
        return safe(value)


def trend(points, tz):
    if not points:
        return "<p>尚无目标验收记录。</p>"
    rows = [(date(p["at"], tz), bar(p["mastery_pct"])) for p in points]
    data = table(("测评时间", "已验证目标达成率"), rows)
    chart = ""
    if len(points) > 1:
        times = [datetime.fromisoformat(p["at"].replace("Z", "+00:00")).timestamp() for p in points]
        span = times[-1] - times[0]
        if span > 0:
            coords = []
            for p, t in zip(points, times):
                coords.append(f"{10 + (t-times[0])*460/span:.1f},{114-p['mastery_pct']:.1f}")
            chart = ('<svg class="plot" viewBox="0 0 480 128" role="img" aria-label="本目标的确认达成率，纵轴零到百分之一百">'
                     '<path d="M10 14V114H470" fill="none" stroke="#a8bbb1"/>'
                     '<polyline fill="none" stroke="#24735a" stroke-width="3" points="' +
                     " ".join(coords) + '"/></svg>')
    return chart + "<details><summary>各次记录与精确数值</summary>" + data + "</details>"


def goal_view(g, active, tz):
    gid = g["goal_id"]
    if not gid:
        return "<h2>总体目标待设定</h2><p>听、说、读、写均待测。设定目标后开始初测。</p>"
    opened = " open" if active else ""
    parts = [f'<details name="goals"{opened}><summary>{safe(g["goal_title"])} · {safe(gid)}',
             " · 当前目标" if active else " · 历史目标", "</summary>",
             table(("进度指标", "当前值"), [
                 ("已验证目标达成率", bar(g["mastery_pct"])),
                 ("具有有效证据的目标比例", bar(g["coverage_pct"])),
                 ("课程单元完成率", bar(g["course_pct"]) + f' ({g["completed_units"]}/{g["total_units"]})'),
                 ("基线缺口弥合率", bar(g["gap_closure_pct"]))]),
             "<h3>测评表现</h3>",
             table(("技能", "初测 / 100", "最近测评 / 100"),
                   [(label, number(g["baseline_skill_scores"].get(k)), number(g["skill_scores"].get(k)))
                    for k, label in SKILLS.items()]),
             f'<p>本目标综合表现　初测 {number(g["baseline_score"])}，最近 {number(g["current_score"])}。</p>']
    if g["score_change"] is not None:
        parts.append(f'<p>同规格测评的描述性变化　{g["score_change"]:+g} 分。</p>')
    elif g["current_assessment"]:
        parts.append("<p>累计独立且可比的两次完整测评后再报告增分。</p>")
    if g["stages"]:
        parts.extend(("<h3>阶段进度</h3>", table(("阶段", "已验证目标", "证据覆盖"),
                     [(safe(s["title"]), bar(s["mastery_pct"]), bar(s["coverage_pct"])) for s in g["stages"]])))
    if g["remaining"]:
        parts.extend(("<h3>接下来需要验证的能力</h3>", bullets(g["remaining"])))
    parts.extend(("<h3>目标达成趋势</h3>", trend(g["trend"], tz), "<h3>能力与证据</h3>"))
    for a in g["atoms"]:
        checks = a["criteria"]["required_checks"]
        c = a["criteria"]
        if c["kind"] == "objective":
            condition = f'至少 {c.get("min_items",5)} 次机会，达到 {c.get("min_percent",80)}%'
        else:
            dims = {"task":"任务完成","delivery":"表达适切","organization":"组织","language":"语言"}
            condition = "、".join(dims[k] for k in c["required_dimensions"]) + f'各达 {c.get("min_dimension_score",3)}/4'
        parts.extend((f'<details><summary>{safe(a["title"])} · {STATES[a["status"]]}</summary>',
                      f'<p>技能　{SKILLS[a["skill"]]}　　权重　{a["weight"]:g}　　验收条件　{safe(condition)}</p>',
                      '<p>必要检查　' + safe("、".join(checks)) + '。两次不同新情境独立通过并间隔至少 7 天。</p>',
                      "<p>证据记录　" + safe("、".join(a["evidence_ids"]) or "尚无合格记录") + "</p></details>"))
    if g["graduation_ready"]:
        parts.append("<p>已满足本目标结业条件。</p>")
    parts.append("</details>")
    return "".join(parts)


def render_page(state, goals):
    tz = state["profile"].get("timezone", "UTC")
    sync = state["sync"]
    status = sync.get("status")
    recorded_sync = SYNC.get(status, "待核实")
    last_verified = sync.get("last_verified_at")
    if status in ("verified", "synced"):
        recorded_sync = "有同步记录"
    verification = f"档案上次核验　{date(last_verified, tz)}" if last_verified else "尚无档案核验时间"
    parts = [f'<p>{safe(state["profile"].get("display_name") or "学习者")} · {date(state["updated_at"], tz)}</p>',
             f'<p class="muted">教学协议 {safe(state["protocol_version"])} · 存档 #{state["revision"]} · {recorded_sync} · {verification}</p>']
    for g in goals:
        parts.append(goal_view(g, g["goal_id"] == state["active_goal_id"], tz))
    if state["next_actions"]:
        parts.extend(("<h2>下一步</h2>", bullets(state["next_actions"][:3])))
    parts.append("<h2>个人学习资料</h2>")
    for kind, label in MATERIALS.items():
        items = [item for item in state["learning_items"] if item.get("type") == kind]
        parts.append(f"<details><summary>{label} · {len(items)} 条</summary>")
        if items:
            rows = [(safe(item.get("text") or item["id"]), safe(item.get("meaning") or "待补充"))
                    for item in items]
            parts.append(table(("学习内容", "释义或纠正说明"), rows))
        else:
            parts.append("<p>尚无记录。</p>")
        parts.append("</details>")
    template = Path(__file__).resolve().parent.parent / "assets" / "dashboard-template.html"
    return template.read_text(encoding="utf-8").replace("{{DASHBOARD_CONTENT}}", "\n".join(parts))
