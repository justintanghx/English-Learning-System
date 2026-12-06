"""Render a self-contained, evidence-led learning snapshot without changing it."""
from datetime import datetime
from html import escape
from math import isfinite
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from runtime_checks import check_timezone
from curriculum_runtime import curriculum_metrics

SKILLS = {"listening": "听力", "speaking": "口语", "reading": "阅读", "writing": "写作"}
STATES = {"missing": "待测", "not_met": "需补强", "provisional": "初次通过",
          "retention_verified": "延迟验证通过", "needs_review": "需复核"}
SYNC = {"verified": "已核验", "pending_sync": "待同步", "offline": "离线",
        "conflict": "有待合并的记录", "failed": "同步未完成", "synced": "已记录同步，待核验"}
MATERIALS = {"word": "生词", "phrase": "短语", "sentence": "重点句", "article": "文章", "error": "易错点"}
ASSESSMENTS = {"baseline": "初测", "stage": "阶段测", "final": "终测"}
DOMAINS = {**SKILLS, "language": "语言支撑"}
DIAGNOSTIC_DOMAINS = ("language", "reading", "listening", "speaking", "writing")
BREAKDOWNS = {
    "easier": "基础题", "core": "核心题", "stretch": "拓展题",
    "gist": "主旨理解", "explicit_detail": "明确信息", "reference_or_cohesion": "指代与衔接",
    "inference_or_intent": "推断与意图", "action_or_synthesis": "行动与整合",
    "contextual_vocabulary": "语境词汇", "collocations_chunks": "搭配与语块",
    "grammar": "语法运用", "pragmatics": "语用判断",
}


def safe(value):
    return escape(str(value), quote=True)


def number(value):
    return f"{value:g}" if numeric(value) else "待测"


def numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def score_values(score):
    """Accept only bounded observed scores; never turn missing evidence into zero."""
    if not isinstance(score, dict):
        return None
    correct, total = score.get("correct"), score.get("total")
    if not numeric(correct) or not numeric(total) or total <= 0 or not 0 <= correct <= total:
        return None
    return correct, total, 100 * correct / total


def percentage(value):
    return f"{value:.1f}".rstrip("0").rstrip(".") if numeric(value) else "待测"


def bar(value):
    if not numeric(value):
        return "—"
    return f'<progress value="{max(0, min(100, value)):g}" max="100"></progress> {value:g}%'


def table(headers, rows):
    head = "".join(f'<th scope="col">{safe(h)}</th>' for h in headers)
    # Cells are escaped at point of interpolation; a few contain generated progress elements.
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return '<div class="table-scroll"><table><thead><tr>' + head + "</tr></thead><tbody>" + body + "</tbody></table></div>"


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
                     '<path d="M10 14V114H470" fill="none" stroke="currentColor" opacity=".25"/>'
                     '<polyline fill="none" stroke="var(--cyan)" stroke-width="3" points="' +
                     " ".join(coords) + '"/></svg>')
    return chart + "<details><summary>各次记录与精确数值</summary>" + data + "</details>"


def score_source(source, tz):
    if not source:
        return "尚无完整有效记录"
    return (safe(ASSESSMENTS.get(source.get("kind"), source.get("kind") or "测评")) +
            " · " + date(source.get("occurred_at"), tz) + " · " + safe(source.get("id", "")))


def graduation_evidence_view(g, tz):
    """Explain the final-assessment source without fabricating a new score."""
    status = g.get("graduation_applicability_status")
    if status is None:
        return ""
    labels = {
        "missing": "尚无本目标可用的正式终测",
        "current_goal_final": "本目标正式终测符合要求",
        "current_final_not_eligible": "本目标最新终测尚不符合结业要求",
        "reused": "原正式终测经复核适用于当前课程结构",
        "revoked": "原终测的本次适用性引用已撤销",
        "withdrawn": "原终测已退出当前结业判断",
        "superseded": "已有后续终测，需要重新核对适用性",
        "later_failure": "后续独立表现未通过，需要补强与复核",
        "needs_review": "证据存在争议，需要复核",
        "incompatible": "终测引用条件不相容，需要重新判断",
    }
    parts = ['<div class="graduation-evidence"><h3>正式结业证据</h3><p><strong>' +
             safe(labels.get(status, "正式终测适用性待复核")) + '</strong></p>']
    source = g.get("graduation_assessment_source")
    if isinstance(source, dict):
        rows = [("原终测记录", safe(source.get("assessment_id") or "待核对")),
                ("证据所属目标", safe(source.get("source_goal_id") or "待核对"))]
        if source.get("revision_id"):
            rows.append(("适用性复核版本", safe(source["revision_id"])))
        if source.get("occurred_at"):
            rows.append(("原终测时间", date(source["occurred_at"], tz)))
        parts.append(table(("依据", "来源"), rows))
    if status == "reused" and g.get("graduation_assessment_reused") is True:
        parts.append('<p>引用原终测的适用性复核结果。原卷与旧分数继续保留原归属，'
                     '本目标没有因此新增考试、初测或增分；能力条目的独立掌握证据仍须满足结业要求。</p>')
    elif status in {"revoked", "withdrawn", "superseded", "later_failure", "needs_review", "incompatible"}:
        parts.append('<p>原始记录继续保留，当前结业判断已停止使用这项引用。'
                     '教师应依据具体缺口安排复核，不重做无关的已完成初测。</p>')
    parts.append('</div>')
    return ''.join(parts)


def formal_score_notes(state, g):
    """Explain the existing scorer's result; never substitute historical blocks."""
    from learning_engine import assessment_score_reasons
    goal = next((row for row in state.get("goal_versions", []) if row.get("id") == g["goal_id"]), {})
    weights = goal.get("score_weights", {})
    records = {row.get("id"): row for row in state.get("assessments", [])
               if isinstance(row, dict) and row.get("goal_id") == g["goal_id"]}
    parts = ['<p class="section-note">语言支撑单列诊断，不重复计入四技能加权综合。'
             '这里的分数是本目标任务表现，不是外部能力等级。</p>']
    for prefix, label, score_key in (("baseline", "初测", "baseline_skill_scores"),
                                     ("current", "最新一轮", "current_assessment_skill_scores")):
        source = g.get(prefix + "_assessment")
        if prefix == "current" and source == g.get("baseline_assessment"):
            continue
        record = records.get(source.get("id")) if isinstance(source, dict) else None
        scores = g.get(score_key, {})
        reasons = assessment_score_reasons(record, scores)
        missing = [domain for domain, weight in weights.items() if weight > 0 and not numeric(scores.get(domain))]
        required = g.get("required_assessment_domains") or list(DIAGNOSTIC_DOMAINS)
        incomplete = [domain for domain in required if not numeric(scores.get(domain))]
        parts.append('<p class="section-note">' + label + '完整有效分项：' + str(len(required) - len(incomplete)) +
                     ' / ' + str(len(required)) + '。该计数与原始诊断小块的保存数量分别显示。</p>')
        if g.get(prefix + "_score") is None:
            parts.append('<div class="score-explanation"><h4>' + label + '综合分暂不能形成</h4>')
            parts.append('<p>缺少完整有效分数的加权域：' + safe('、'.join(DOMAINS[d] for d in missing) or '目标权重待核对') +
                         '。保留原定权重，未用零分或其他轮次成绩替代。</p>')
            parts.append('</div>')
        if incomplete:
            parts.append(table((label + "待补证项目", "原因"), [
                (safe(DOMAINS[domain]), safe('；'.join(reasons[domain]))) for domain in incomplete]))
    if weights:
        parts.append('<p class="section-note">已冻结的综合权重：' + safe('；'.join(
            DOMAINS[domain] + ' ' + percentage(weight * 100) + '%' for domain, weight in weights.items())) + '。</p>')
    return ''.join(parts)


def goal_view(g, active, tz, state=None):
    gid = g["goal_id"]
    if not gid:
        return "<h2>总体目标待设定</h2><p>听、说、读、写均待测。设定目标后开始初测。</p>"
    opened = " open" if active else ""
    if g.get("assessment_mode") == "goal_referenced_v1":
        parts = [f'<details class="goal-panel" name="goals"{opened}><summary>{safe(g["goal_title"])} · ' +
                 ('当前目标' if active else '历史目标') + '</summary>',
                 table(("进度指标", "当前值"), [("已验证稳固掌握的目标", bar(g["mastery_pct"])),
                      ("具有有效能力证据的目标", bar(g["coverage_pct"])), ("课程单元完成率", bar(g["course_pct"]))])]
        if active:
            parts.append('<p>本轮任务成绩、目标标准和补足安排见上方“目标测评成绩与补足路径”。课堂活动完成与稳固掌握分别核对。</p>')
        else:
            parts.append(target_assessment_view(g.get("goal_assessment")))
        if g["stages"]:
            parts.append(table(("阶段", "稳固掌握", "证据覆盖"), [(safe(s["title"]), bar(s["mastery_pct"]), bar(s["coverage_pct"])) for s in g["stages"]]))
        if g["atoms"]:
            parts.append(table(("目标能力", "目前证据状态", "权重"), [(safe(a["title"]), safe(STATES.get(a["status"], a["status"])), number(a["weight"])) for a in g["atoms"]]))
        parts.append(graduation_evidence_view(g, tz))
        parts.append('</details>')
        return ''.join(parts)
    parts = [f'<details class="goal-panel" name="goals"{opened}><summary>{safe(g["goal_title"])} · {safe(gid)}',
             " · 当前目标" if active else " · 历史目标", "</summary>",
             '<div class="goal-metrics">' + "".join(
                 '<div class="metric-card"><span>' + label + '</span><strong>' +
                 (percentage(g[key]) + '%' if numeric(g[key]) else '待测') + '</strong></div>'
                 for key, label in (("mastery_pct", "已验证目标达成率"), ("coverage_pct", "有效证据覆盖"),
                                    ("course_pct", "课程单元完成率"))) + '</div>',
             table(("进度指标", "当前值"), [
                 ("已验证目标达成率", bar(g["mastery_pct"])),
                 ("具有有效证据的目标比例", bar(g["coverage_pct"])),
                 ("课程单元完成率", bar(g["course_pct"]) + f' ({g["completed_units"]}/{g["total_units"]})'),
                 ("基线缺口弥合率", bar(g["gap_closure_pct"]))]),
             "<h3>测评表现</h3>",
             table(("技能", "初测 / 100", "最近完整有效分项 / 100", "分项来源与时间"),
                   [(label, number(g["baseline_skill_scores"].get(k)), number(g["skill_scores"].get(k)),
                     score_source(g.get("skill_score_sources", {}).get(k), tz))
                    for k, label in DOMAINS.items()]),
             '<p>各分项按所列日期保留最近完整有效表现；本轮综合只使用本轮同一份测评的分数。</p>',
             f'<p>本目标综合表现　初测 {number(g["baseline_score"])}，最新一轮 {number(g["current_score"])}。</p>']
    if state is not None:
        parts.append(formal_score_notes(state, g))
    if g.get("current_assessment"):
        parts.append('<p>最新一轮　' + score_source(g["current_assessment"], tz) + '。</p>')
        missing = g.get("current_assessment_missing_domains", [])
        if missing:
            parts.append('<p>本轮尚无完整有效分数　' + safe("、".join(DOMAINS.get(d, d) for d in missing)) + '。</p>')
    if g.get("required_assessment_domains"):
        parts.append('<p>本目标终测范围　' + safe("、".join(DOMAINS.get(d, d) for d in g["required_assessment_domains"])) + '。</p>')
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
    parts.append(graduation_evidence_view(g, tz))
    if g["graduation_ready"]:
        parts.append("<p>已满足本目标结业条件。</p>")
    parts.append("</details>")
    return "".join(parts)


def canonical_domain(block):
    domain = block.get("domain", "")
    return "language" if domain == "language_support" else domain if isinstance(domain, str) else ""


def diagnostic_blocks(diagnostic):
    blocks = diagnostic.get("blocks", [])
    return [b for b in blocks if isinstance(b, dict)] if isinstance(blocks, list) else []


def latest_blocks(blocks):
    """Choose saved completion records, keeping every original in the source table."""
    superseded = {b["supersedes_partial_event_id"] for b in blocks
                  if isinstance(b.get("supersedes_partial_event_id"), str)}
    current = {}
    for block in blocks:
        identifier = block.get("event_id", block.get("id"))
        if (block.get("kind") != "baseline_block_completed" or
                (isinstance(identifier, str) and identifier in superseded)):
            continue
        domain = canonical_domain(block)
        if domain not in DIAGNOSTIC_DOMAINS:
            continue
        prior = current.get(domain)
        if prior is None or block_time(block) >= block_time(prior):
            current[domain] = block
    return current


def block_time(block):
    try:
        return datetime.fromisoformat(block.get("occurred_at", "").replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError, TypeError, OverflowError):
        return float("-inf")


def explicitly_unanswered(row):
    return (row.get("submitted") is False or row.get("answered") is False or
            row.get("status") in ("unanswered", "not_administered", "pending"))


def diagnostic_condition(block):
    """Describe saved modality limits, without promoting an aggregate to a score.

    Completion events preserve provenance. Their names do not certify complete
    acoustic evidence, rubric coverage or the formal scorer's eligibility.
    """
    domain = canonical_domain(block)
    nodes = [block]
    for key in ("conditions", "assessment_conditions"):
        if isinstance(block.get(key), dict):
            nodes.append(block[key])
    for key in ("performances", "tasks", "responses"):
        values = block.get(key, [])
        if isinstance(values, list):
            nodes.extend(row for row in values if isinstance(row, dict) and not explicitly_unanswered(row))
    if domain == "speaking":
        modes = {node.get(key) for node in nodes
                 for key in ("kind", "input_mode", "response_mode", "response_kind", "modality")
                 if isinstance(node.get(key), str)}
        dimensions_missing = any(isinstance(node.get("dimensions"), dict) and
                                 node["dimensions"].get("delivery") is None for node in nodes)
        if any(node.get("audio_observed") is False for node in nodes) or modes & {"typed", "text", "transcript"}:
            return "待音频", "部分或全部口语任务只有键入/转写，或声音维度缺失；保留已有语言表现，完整口语分数待音频。"
        if not any(node.get("audio_observed") is True for node in nodes):
            return "音频待核对", "记录没有明确确认口语原音已被实际听取，不能仅凭完成标记确认完整口语分数。"
        if dimensions_missing:
            return "声音评分待补齐", "已记录实际听取原音，但部分声音维度尚未评分；先复核已有原音，不因此要求重做整套初测。"
    elif domain == "listening":
        if any(node.get("audio_delivered") is False or node.get("transcript_exposed") is True for node in nodes):
            return "听音条件待核对", "实际听音或作答前文字隐藏条件不满足；原记录保留，完整听力分数需复核。"
        if not any(node.get("audio_delivered") is True for node in nodes) or not any(node.get("transcript_exposed") is False for node in nodes):
            return "音频待核对", "记录尚未明确实际听音与文字隐藏条件；本区不据此确认完整听力分数。"
    if score_values(block.get("score")) is None:
        return "分数待核对", "已保存诊断记录，尚无可展示的原记录总分；请核对任务评分与缺项。"
    return "已有记录分数", "分数沿用原记录；完整有效性仍以正式评分、复核和作答条件为准。"


def diagnostic_source(diagnostic, blocks, active_goal_id=None):
    intent = diagnostic.get("goal_intent")
    intent = intent if isinstance(intent, dict) else {}
    identifiers = {value for value in (diagnostic.get("goal_id"), diagnostic.get("reserved_goal_id"),
                                       intent.get("goal_id"), intent.get("reserved_goal_id"))
                   if isinstance(value, str) and value}
    identifiers.update(block[key] for block in blocks for key in ("goal_id", "reserved_goal_id")
                       if isinstance(block.get(key), str) and block[key])
    source = "、".join(sorted(identifiers)) if identifiers else "原记录未明确绑定正式目标"
    if active_goal_id and identifiers == {active_goal_id}:
        relationship = "记录注明与当前目标有关；正式分项和综合仍按该目标的完整测评单独计算。"
    elif active_goal_id:
        relationship = "历史诊断单独展示，未复制为当前目标的初测成绩，也未改变当前目标的权重或分母。"
    else:
        relationship = "正式目标冻结后仍保留这份诊断及来源；目前不据此编造综合成绩。"
    return '<p class="section-note"><strong>原诊断目标来源</strong> ' + safe(source) + '。' + safe(relationship) + '</p>'


def score_ring(values, label, pending=False):
    if values is None:
        return ('<div class="ring-empty"><strong>' + ('待测' if pending else '待核对') +
                '</strong><span>' + ('尚无完整初测记录' if pending else '记录未提供可展示的完整分数') + '</span></div>')
    correct, total, pct = values
    description = f"{label}，{correct:g} / {total:g}，{percentage(pct)}%"
    return ('<div class="score-ring"><svg viewBox="0 0 220 220" role="img" aria-label="' + safe(description) + '">'
            '<circle class="ring-orbit" cx="110" cy="110" r="103"/>'
            '<circle class="ring-track" cx="110" cy="110" r="86"/>'
            f'<circle class="ring-value" cx="110" cy="110" r="86" pathLength="100" '
            f'stroke-dasharray="{pct:.5f} {100-pct:.5f}" transform="rotate(-90 110 110)"/>'
            '</svg><div class="ring-label" aria-hidden="true"><span>本次得分率</span>'
            f'<strong>{percentage(pct)}<small>%</small></strong><span>{correct:g} / {total:g}</span></div></div>')


def domain_cards(current):
    cards = []
    for domain in DIAGNOSTIC_DOMAINS:
        block = current.get(domain)
        values = score_values(block.get("score")) if block else None
        label = DOMAINS[domain]
        status, condition = diagnostic_condition(block) if block else ("待测", "尚无诊断完成记录。")
        limited = status in ("待音频", "音频待核对", "听音条件待核对", "声音评分待补齐")
        if values and not limited:
            correct, total, pct = values
            result = f'<strong>{percentage(pct)}<small>%</small></strong><span>{correct:g} / {total:g}</span>'
            meter = f'<progress value="{pct:.5f}" max="100" aria-label="{label}本次得分率"></progress>'
        else:
            result = '<strong class="untested">' + status + '</strong><span>' + (
                "已保存原诊断记录" if block else "尚无完整初测记录") + '</span>'
            if values:
                result += '<span>原记录 ' + percentage(values[2]) + '%（' + f'{values[0]:g} / {values[1]:g}' + '），不作完整有效分数</span>'
            meter = '<div class="empty-meter" aria-hidden="true"></div>'
        cards.append(f'<article class="domain-card {"completed" if block else "not-tested"}">'
                     f'<div class="domain-top"><h3>{label}</h3><span class="domain-state">{status}</span></div>'
                     '<div class="domain-score">' + result + '</div>' + meter +
                     '<p class="section-note">' + safe(condition) + '</p></article>')
    return '<div class="domain-grid">' + ''.join(cards) + '</div>'


def breakdown_chart(mapping, title, subtitle):
    if not isinstance(mapping, dict) or not mapping:
        return ''
    rows, available = [], []
    for key, score in mapping.items():
        values = score_values(score)
        label = BREAKDOWNS.get(key, key)
        if values:
            correct, total, pct = values
            available.append((label, correct, total, pct))
            rows.append('<div class="chart-row"><div class="chart-label"><span>' + safe(label) + '</span>'
                        f'<span><b>{correct:g} / {total:g}</b> <em>{percentage(pct)}%</em></span></div>'
                        f'<progress value="{pct:.5f}" max="100" aria-label="' + safe(label) + '得分率"></progress></div>')
        else:
            rows.append('<div class="chart-row"><div class="chart-label"><span>' + safe(label) + '</span>'
                        '<span>分数待核对</span></div></div>')
    observation = ''
    if len(available) > 1:
        high = max(value[3] for value in available)
        low = min(value[3] for value in available)
        if high != low:
            def describe_extreme(pct):
                return '、'.join('<b>' + safe(label) + f'</b>（{correct:g}/{total:g}）'
                                for label, correct, total, value in available if value == pct)
            observation = ('<p class="chart-observation">本次样本最高：' + describe_extreme(high) +
                           '；最低：' + describe_extreme(low) + '。</p>')
    return ('<section class="chart-card"><h4>' + safe(title) + '</h4><p class="chart-subtitle">' + safe(subtitle) +
            '</p><div class="chart-bars">' + ''.join(rows) + '</div>' + observation + '</section>')


def submitted_record(row):
    """Only render submitted-response metadata, never a frozen unanswered item."""
    if explicitly_unanswered(row):
        return False
    if row.get("type") == "unable_to_respond" or row.get("kind") == "unable_to_respond":
        return True
    response = row.get("response")
    if isinstance(response, str) and response.strip():
        return True
    if isinstance(response, (list, dict)) and response:
        return True
    return bool(row.get("evidence_ref") or row.get("response_ref") or row.get("raw_response_ref"))


def response_evidence(block, index):
    responses = block.get("responses", [])
    if not isinstance(responses, list) or not responses:
        responses = block.get("performances", [])
    responses = [r for r in responses if isinstance(r, dict) and submitted_record(r)] if isinstance(responses, list) else []
    if not responses:
        return '<p class="empty-note">该完成记录未附逐题评分；请以原始试卷与证据为准。</p>'
    cards, counts = [], {"correct": 0, "incorrect": 0, "partial": 0, "unknown": 0, "guessed": 0}
    for position, response in enumerate(responses, 1):
        scored, maximum = response.get("score"), response.get("max_score")
        valid = response.get("valid")
        known = (valid is True and numeric(scored) and numeric(maximum) and maximum > 0 and
                 0 <= scored <= maximum)
        outcome = ("correct" if scored == maximum else "incorrect" if scored == 0 else "partial") if known else "unknown"
        counts[outcome] += 1
        note = response.get("note")
        note = note if isinstance(note, str) else ''
        negative_guess = any(term in note.lower() for term in ("没有猜", "不是猜", "未猜", "not guess", "didn't guess", "no guess"))
        guessed = response.get("guessed") is True or (not negative_guess and ("猜" in note or "guess" in note.lower()))
        counts["guessed"] += int(guessed)
        labels = {"correct": "得分", "incorrect": "未得分", "partial": "部分得分", "unknown": "待核对"}
        marks = {"correct": "✓", "incorrect": "×", "partial": "◐", "unknown": "?"}
        identifier = response.get("item_id") or response.get("task_id") or f"题目 {position}"
        result = f'{scored:g} / {maximum:g}' if known else '评分待核对'
        details = '<p><b>评分记录</b>　' + labels[outcome] + ' · ' + result + '</p>'
        if "critical_fact_pass" in response:
            fact = response["critical_fact_pass"]
            details += '<p><b>关键事实检查</b>　' + ("通过" if fact is True else "未通过" if fact is False else "待核对") + '</p>'
        if note:
            details += '<p><b>作答时备注</b>　' + safe(note) + '</p>'
        if isinstance(response.get("rationale"), str) and response["rationale"].strip():
            details += '<p><b>原记录评分理由</b>　' + safe(response["rationale"]) + '</p>'
        if isinstance(response.get("modality"), str):
            details += '<p><b>实际作答方式</b>　' + safe(response["modality"]) + '</p>'
        dimensions = response.get("dimensions")
        if isinstance(dimensions, dict):
            dimension_labels = {"task": "任务完成", "delivery": "声音/表达适切", "organization": "组织", "language": "语言"}
            details += table(("原评分维度", "原记录 / 4"), [(label, number(dimensions[key])
                             if numeric(dimensions.get(key)) and 0 <= dimensions[key] <= 4 else "待补证/评分")
                             for key, label in dimension_labels.items()])
            if canonical_domain(block) == "speaking" and dimensions.get("delivery") is None:
                details += '<p class="evidence-caution">声音维度待补证或评分；已记录的文字表达分项不组成完整口语分数。</p>'
        if guessed:
            details += '<p class="evidence-caution">记录包含猜测标记；该提示不改变原评分。</p>'
        details += '<p class="muted">原始答案保留在学习档案中，本报告展示评分与备注。</p>'
        cards.append(f'<details class="item-card {outcome}" data-outcome="{outcome}" data-guessed="{str(guessed).lower()}">'
                     '<summary><span class="item-mark" aria-hidden="true">' + marks[outcome] + '</span>'
                     '<span class="item-name">' + safe(identifier) + '</span>'
                     '<span class="item-result">' + labels[outcome] + (' · 猜测' if guessed else '') + '</span></summary>'
                     '<div class="item-detail">' + details + '</div></details>')
    filters = ''.join(f'<button type="button" data-filter="{value}" aria-pressed="{str(value == "all").lower()}">{label}</button>'
                      for value, label in (("all", "全部题目"), ("incorrect", "未得分"), ("guessed", "有猜测标记")))
    summary = f'全部 {len(responses)} 题 · 得分 {counts["correct"]} · 未得分 {counts["incorrect"]}'
    if counts["partial"]:
        summary += f' · 部分得分 {counts["partial"]}'
    if counts["unknown"]:
        summary += f' · 待核对 {counts["unknown"]}'
    if counts["guessed"]:
        summary += f' · 有猜测标记 {counts["guessed"]}'
    return (f'<section class="item-evidence" aria-labelledby="items-{index}"><div class="section-line">'
            f'<div><h4 id="items-{index}">逐题证据</h4><p class="muted">点击题目查看原评分与备注；筛选只改变展示。</p></div>'
            '<div class="item-filters js-only" role="group" aria-label="筛选题目">' + filters + '</div></div>'
            '<p class="evidence-count" aria-live="polite">' + summary + '</p><div class="item-grid">' + ''.join(cards) +
            '</div><p class="filter-empty" hidden>当前筛选下没有题目。</p></section>')


def diagnostic_interpretation_view(diagnostic, tz):
    """Display attributed teacher interpretation only when its sources resolve."""
    blocks = diagnostic_blocks(diagnostic)
    known = set()
    for block in blocks:
        for key in ("event_id", "id", "form_id"):
            if isinstance(block.get(key), str) and block[key]:
                known.add(block[key])
        for key in ("responses", "performances"):
            rows = block.get(key, [])
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, dict) or not submitted_record(row):
                    continue
                for ref in ("item_id", "task_id", "evidence_ref", "response_ref", "raw_response_ref"):
                    if isinstance(row.get(ref), str) and row[ref]:
                        known.add(row[ref])
    interpretation = diagnostic.get("interpretation", {})
    interpretation = interpretation if isinstance(interpretation, dict) else {}
    try:
        reviewed = datetime.fromisoformat(interpretation.get("reviewed_at", "").replace("Z", "+00:00"))
        review_time_valid = reviewed.tzinfo is not None and reviewed.utcoffset() is not None
    except (AttributeError, ValueError, TypeError):
        review_time_valid = False
    reviewed = (interpretation.get("review_status") in ("reviewed", "single_rater_disclosed") and
                isinstance(interpretation.get("reviewer"), str) and interpretation["reviewer"].strip() and review_time_valid)
    rows = interpretation.get("skills", [])
    rows = rows if isinstance(rows, list) else []
    parts = ['<section class="section-block evidence-panel assessment-interpretation"><div class="section-heading">'
             '<h2>测评解释与教学起点</h2></div>']
    displayed = 0
    if reviewed:
        for row in rows:
            if not isinstance(row, dict) or row.get("domain") not in DOMAINS:
                continue
            refs = row.get("evidence_refs", [])
            if (not isinstance(refs, list) or not refs or
                    any(not isinstance(ref, str) or ref not in known for ref in refs) or
                    not isinstance(row.get("summary"), str) or not row["summary"].strip()):
                continue
            displayed += 1
            parts.append('<article class="interpretation-domain"><h3>' + DOMAINS[row["domain"]] +
                         '</h3><p>' + safe(row["summary"]) + '</p>')
            for key, label in (("strengths", "已有表现"), ("gaps", "优先补强")):
                items = row.get(key, [])
                items = [text for text in items if isinstance(text, str) and text.strip()] if isinstance(items, list) else []
                if items:
                    parts.append('<h4>' + label + '</h4>' + bullets(items))
            descriptor_refs = row.get("descriptor_refs", [])
            descriptor_comment = row.get("descriptor_comment")
            if (isinstance(descriptor_refs, list) and descriptor_refs and
                    all(isinstance(ref, str) and ref.strip() for ref in descriptor_refs) and
                    isinstance(descriptor_comment, str) and descriptor_comment.strip()):
                parts.append('<p><b>教师依据描述项的暂定解释</b>　' + safe(descriptor_comment) +
                             '</p><p>描述项来源：' + safe('；'.join(descriptor_refs)) +
                             '。这是有来源的教学判断，不是等级认证或分数换算。</p>')
            parts.append('<p class="section-note">原始证据：' + safe('；'.join(refs)) + '</p></article>')
    if displayed:
        parts.append('<p class="section-note">解读记录：' + safe(interpretation["reviewer"]) + ' · ' +
                     date(interpretation["reviewed_at"], tz) + '。报告仅呈现已记录且有来源的教师解读，不自动证明判断正确。</p>')
    else:
        parts.append('<p>尚未保存带原始证据引用的教师解读。已有得分仍保留；教师需要说明已能完成的任务、具体困难及下一步教学。</p>')
    parts.append('<p><b>外部等级</b>　当前试卷没有经验证的等级换算；不按正确率或课程完成率直接贴等级。'
                 '有充分描述项与作答依据时，可另列分技能的暂定教学解释。</p>')
    parts.append('<p><b>词汇量</b>　未提供可核对的独立词汇量测量。普通试卷得分、课程词表或个人生词本条目数不能换算为总词汇量。'
                 '独立测量应另附工具来源、版本、计量单位、抽样范围、实际条件和估算限制。</p></section>')
    return ''.join(parts)


def diagnostic_view(diagnostic, tz, *, historical=False, active_goal_id=None):
    """Render observed initial-test evidence, without inventing a goal or ability level."""
    blocks = diagnostic_blocks(diagnostic)
    current = latest_blocks(blocks)
    newest = max(current.values(), key=block_time) if current else None
    newest_label = DOMAINS.get(canonical_domain(newest), "诊断") if newest else "初测"
    intent = diagnostic.get("goal_intent", {})
    intent = intent if isinstance(intent, dict) else {}
    next_domain = next((d for d in DIAGNOSTIC_DOMAINS if d not in current), None)
    next_block = str(diagnostic.get("next_block", ""))
    for domain in DIAGNOSTIC_DOMAINS:
        if domain in next_block and domain not in current:
            next_domain = domain
            break
    headline = newest_label + "诊断记录已保存" if newest else "从第一份证据开始"
    heading = "原始诊断记录" if historical else "诊断记录已汇总" if len(current) == len(DIAGNOSTIC_DOMAINS) else "初测进行中"
    parts = ['<section class="hero"><div class="hero-copy"><p class="eyebrow"><span class="signal-dot"></span> INITIAL ASSESSMENT</p>',
             '<h2>' + heading + '</h2><p class="hero-headline">' + safe(headline) + '</p>']
    if intent.get("summary"):
        parts.append('<p class="goal-intent"><span>学习目标意向</span>' + safe(intent["summary"]) + '</p>')
    parts.append('<p class="hero-note">诊断记录已汇总与完整有效分数齐备分别核对；缺音频、缺评分和未测项目不按零分处理。</p>')
    parts.append(diagnostic_source(diagnostic, blocks, active_goal_id))
    pending_conditions = [DOMAINS[domain] + '：' + diagnostic_condition(block)[0]
                          for domain, block in current.items() if diagnostic_condition(block)[0] != "已有记录分数"]
    next_label = '；'.join(pending_conditions) or DOMAINS.get(next_domain, "核对正式评分及报告")
    parts.append('<div class="hero-stats"><div><span>诊断记录领域数</span><strong>' + str(len(current)) +
                 ' <small>/ 5</small></strong></div><div><span>记录核对</span><strong class="text-stat">' +
                 safe(next_label) + '</strong></div><div><span>证据归属</span>'
                 '<strong class="text-stat">保留原诊断</strong></div></div></div>')
    newest_values = score_values(newest.get("score")) if newest else None
    if newest and diagnostic_condition(newest)[0] != "已有记录分数":
        newest_values = None
    parts.append('<div class="hero-visual"><p class="visual-label">' + safe(newest_label) + (' · 最近记录' if newest else ' · 等待记录') + '</p>' +
                 score_ring(newest_values, newest_label, pending=newest is None) +
                 '<p class="visual-foot">单次初测结果<br>不代表总体目标达成率</p></div></section>')
    parts.extend(('<section class="section-block" aria-labelledby="domain-title"><div class="section-heading">'
                  '<div><p class="eyebrow">ASSESSMENT MAP</p><h2 id="domain-title">初测全景</h2></div>'
                  '<p>已有分数按原记录呈现，完整有效性和模态条件另列。</p></div>', domain_cards(current),
                  '<p class="section-note">以上为诊断小块的保存状态，不是课程完成率，也不等于五域均有完整有效分数。</p></section>'))
    for index, block in enumerate(sorted(current.values(), key=block_time, reverse=True)):
        label = DOMAINS[canonical_domain(block)]
        values = score_values(block.get("score"))
        score_text = f'{values[0]:g} / {values[1]:g}' if values else '分数待核对'
        parts.append('<section class="section-block evidence-panel diagnostic-panel"><div class="section-heading"><div>'
                     '<p class="eyebrow">EVIDENCE PROFILE</p><h2>' + label + ' · 本次诊断</h2></div>'
                     '<div class="section-score"><strong>' + score_text + '</strong><span>' +
                     date(block.get("occurred_at"), tz) + '</span></div></div><div class="chart-grid">')
        charts = (breakdown_chart(block.get("breakdown_by_function"), "阅读功能", "按已保存的阅读功能分组 · 分母为本次题数") +
                  breakdown_chart(block.get("breakdown_by_construct"), "语言分项", "按已保存的语言构念分组 · 分母为本次题数") +
                  breakdown_chart(block.get("breakdown_by_stratum"), "难度分层", "按原试卷分层展示 · 不换算能力等级"))
        parts.append(charts or '<p class="empty-note">该记录未附分项分解，保留原始总分。</p>')
        parts.append('</div><p class="section-note">' + safe(diagnostic_condition(block)[1]) +
                     '</p><p class="section-note">分项反映本次样本表现。不同分项的题数与难度可能不同，单次结果不用于推断持续提升。</p>')
        responses = block.get("responses", [])
        fact_checks = [r["critical_fact_pass"] for r in responses if isinstance(r, dict) and submitted_record(r) and
                       r.get("valid") is True and isinstance(r.get("critical_fact_pass"), bool)] if isinstance(responses, list) else []
        if fact_checks:
            parts.append('<p class="section-note">本次关键事实检查样本：' + str(sum(fact_checks)) + ' / ' + str(len(fact_checks)) +
                         ' 通过。仅统计附有检查标记的题目，不代表总体目标达成。</p>')
        parts.append(response_evidence(block, index))
        parts.append('</section>')
    if blocks:
        rows = []
        for block in blocks:
            score = block.get("score", {})
            score = score if isinstance(score, dict) else {}
            values = score_values(score)
            recorded = (f'{values[0]:g} / {values[1]:g}') if values else '分数未完整；见原始记录'
            label = DOMAINS.get(canonical_domain(block), "诊断小块")
            rows.append((safe(label), recorded, date(block.get("occurred_at"), tz), safe(block.get("form_id", ""))))
        parts.extend(('<details class="source-records"><summary>已保存的初测小块 · 原始记录索引</summary>',
                      table(("项目", "原记录结果", "作答时间", "试卷编号"), rows),
                      '<p class="muted">以上沿用已保存结果；完成标记不替代完整评分与音频证据核对。</p></details>'))
    parts.append(diagnostic_interpretation_view(diagnostic, tz))
    return ''.join(parts)


def save_status(state, tz, verification_receipt):
    """A caller-verified receipt is current evidence; checkpoint sync fields are history.

    The engine must validate identity, revision and the original checkpoint byte hash
    before passing a receipt. This presentation layer never declares its own network
    verification and never modifies the immutable checkpoint.
    """
    sync = state["sync"]
    status = sync.get("status")
    recorded = "有同步记录" if status in ("verified", "synced") else SYNC.get(status, "待核实")
    old_time = date(sync.get("last_verified_at"), tz)
    receipt = verification_receipt if isinstance(verification_receipt, dict) else {}
    verified = (receipt.get("verified") is True and receipt.get("revision") == state["revision"] and
                receipt.get("manifest_revision") == state["revision"] and bool(receipt.get("verified_at")) and
                bool(receipt.get("checkpoint_sha256")))
    historical = ('检查点生成时的保存状态：' + safe(recorded) + '；记录中的上次核验：' + old_time + '。')
    if verified:
        view_note = '本报告基于档案 #' + safe(state["revision"]) + ' 生成。'
        return ('<aside class="save-banner verified"><div><span class="status-light" aria-hidden="true"></span>'
                '<strong>档案指针 #' + safe(state["revision"]) + ' 已核验</strong><span>来源：独立回执</span></div>'
                '<p>独立核验回执 · ' + date(receipt["verified_at"], tz) + ' · ' + view_note + '</p>'
                '<p>此回执证明所列时间的档案发布；本页是该修订的报告快照，不表示新生成的 HTML 已上传，也不自动刷新后续进度。</p>'
                '<details><summary>查看检查点中的历史保存记录</summary><p>' + historical +
                '不可变检查点保留当时状态，当前结论来自与其原字节绑定的独立回执。</p></details></aside>')
    return ('<aside class="save-banner"><div><span class="status-light" aria-hidden="true"></span>'
            '<strong>检查点生成时的保存状态 · ' + safe(recorded) + '</strong><span>存档 #' + safe(state["revision"]) + '</span></div>'
            '<p>记录中的上次核验：' + old_time + '。本报告未载入针对本版主档的独立发布回执。</p></aside>')


def quality_view(state, tz, quality_review):
    """Display only an already-bound, answer-free quality summary.

    The caller must use assessment_quality.report_context() with the original
    form, review and checkpoint files. This renderer does not verify those
    files or turn a reviewer's semantic judgement into an automated finding.
    Free-text findings, item keys, responses, references and extra fields are
    deliberately outside this presentation allowlist.
    """
    header = ('<section class="section-block evidence-panel quality-panel" aria-labelledby="quality-title">'
              '<div class="section-heading"><div><p class="eyebrow">ASSESSMENT QUALITY</p>'
              '<h2 id="quality-title">测评质量记录</h2></div><p>审查结论与原成绩分别保存。</p></div>')
    if quality_review is None:
        return (header + '<p class="empty-note">未提供与本版档案绑定的审查记录。</p>'
                '<p class="section-note">原有作答、成绩和续学断点继续保留；此处没有把未审查记录标为已通过。</p></section>')
    context = quality_review if isinstance(quality_review, dict) else {}
    reviews = context.get("reviews")
    if (type(context.get("checkpoint_revision")) is not int or
            context["checkpoint_revision"] != state["revision"] or
            not isinstance(reviews, list) or not reviews or
            any(not isinstance(review, dict) for review in reviews)):
        return (header + '<p class="empty-note">审查记录未通过本版档案绑定，未展示其结论。</p>'
                '<p class="section-note">原有作答和成绩保持不变，审查记录需重新核对。</p></section>')
    counts = ("items_reviewed", "items_total", "unresolved_items", "scoring_disputes")
    if any(type(review.get(key)) is not int or review[key] < 0
           for review in reviews for key in counts):
        return header + '<p class="empty-note">审查统计待核对，未展示审查结论。</p></section>'
    if any(review["items_reviewed"] > review["items_total"] or
           review["unresolved_items"] > review["items_total"] or
           review["scoring_disputes"] > review["items_total"] for review in reviews):
        return header + '<p class="empty-note">审查统计待核对，未展示审查结论。</p></section>'
    modes = {"retrospective": "事后审查", "pre_administration": "施测前审查"}
    statuses = {"recorded_review_complete": "审查记录完整", "needs_review": "有待核项目"}
    totals = {key: sum(review[key] for review in reviews) for key in counts}
    metrics = '<div class="goal-metrics">' + ''.join(
        '<div class="metric-card"><span>' + label + '</span><strong>' + value + '</strong></div>'
        for label, value in (
            ("逐题审查记录", f'{totals["items_reviewed"]} / {totals["items_total"]}'),
            ("尚待解决的题目", str(totals["unresolved_items"])),
            ("评分分歧题目", str(totals["scoring_disputes"])))) + '</div>'
    rows = [(safe(DOMAINS.get("language" if review.get("domain") == "language_support" else review.get("domain"), "测评")),
             modes.get(review.get("review_type"), "审查类型待核对"),
             date(review.get("reviewed_at"), tz),
             f'{review["items_reviewed"]} / {review["items_total"]}',
             str(review["unresolved_items"]), str(review["scoring_disputes"]),
             statuses.get(review.get("status"), "记录状态待核对")) for review in reviews]
    return (header + '<p>绑定学习档案 #' + safe(state["revision"]) + '；原题、原作答和原分数保持不变。</p>' + metrics +
            table(("领域", "审查方式", "实际审查时间", "已记录 / 题数", "待解决", "评分分歧", "记录状态"), rows) +
            '<p class="section-note">事后审查不补作考前审核。评分分歧题目可能已计入待解决题目，两列不相加。</p>'
            '<p class="section-note">程序核对记录结构、算术与文件绑定；题目合理性、实际作答条件和评分依据由审查者结合原材料判断。'
            '记录完整不表示教育效果已验证或取得外部等级认证。</p></section>')


def duration_range(budget):
    return (f'{number(budget.get("min_minutes"))}–{number(budget.get("max_minutes"))} 分钟'
            f' · 计划 {number(budget.get("likely_minutes"))} 分钟')


def curriculum_view(state, goals, tz):
    """Render the frozen catalogue; displayed snapshots never update records."""
    course = curriculum_metrics(state)
    opening = ('<section class="section-block curriculum-panel"><div class="section-heading"><div>'
               '<p class="eyebrow">YOUR COURSE · STABLE BY DESIGN</p><h2>完整课程地图</h2></div>'
               '<p>目标稳定 · 路径有据调整 · 每课留证</p></div>')
    if course.get("status") == "not_planned":
        return (opening + '<div class="course-empty"><strong>逐课课程表尚未封存</strong>'
                '<p>完成必要诊断后，教师会呈现阶段、单元、每课内容、时间预算与验收安排，'
                '经学习者接受后开始。已有旧课程继续原断点；升级不会重新编写目录。</p>'
                '<p>未封存课程时不显示虚构的完成率或剩余课时。</p></div></section>')
    current_goal = next((g for g in goals if g.get("goal_id") == course["goal_id"]), {})
    completed, total = course["completed_lessons"], course["total_lessons"]
    remaining, planned = course["remaining_minutes"], course["planned_minutes"]
    parts = [opening, '<div class="course-header"><div><h3>' + safe(course["title"]) + '</h3><p>' +
             safe(course["plan_id"]) + ' · 接受于 ' + date(course.get("accepted_at"), tz) + '</p></div>' +
             '<span class="course-lock">已封存课程版本</span></div>',
             '<div class="course-stats">']
    stats = [("已完成课次", f'{completed} / {total}', f'剩余 {course["remaining_lessons"]} 课'),
             ("课程完成率", percentage(course["course_pct"]) + '%', "按完整完成的课次计算"),
             ("活动工作量完成率", percentage(course["course_minutes_pct"]) + '%', "按已完成且证据齐备的计划活动计算"),
             ("本目标累计时间", number(course.get("goal_actual_minutes", course["actual_minutes"])) + ' 分钟', "跨课程版本去重，不等于已掌握能力")]
    for label, value, note in stats:
        parts.append('<div class="metric-card"><span>' + label + '</span><strong>' + safe(value) +
                     '</strong><small>' + safe(note) + '</small></div>')
    parts.append('</div><div class="course-budget"><p><strong>全程预算</strong> ' + duration_range(planned) +
                 '</p><p><strong>未完成活动预算</strong> ' + duration_range(remaining) + '</p>')
    baseline_goal = next((g for g in state.get("goal_versions", []) if g["id"] == course["goal_id"]), {})
    baseline_minutes = sum(u.get("planned_minutes", 0) for u in baseline_goal.get("units", []))
    parts.append('<p><strong>原始目标预算</strong> ' + number(baseline_minutes) + ' 分钟 · '
                 '<strong>当前课程预算</strong> ' + number(planned["likely_minutes"]) + ' 分钟</p>' +
                 '<p>本版本新增实际投入 ' + number(course.get("current_plan_actual_minutes", course["actual_minutes"])) +
                 ' 分钟；全档案课程累计 ' + number(course["actual_minutes"]) + ' 分钟。</p>')
    if abs(baseline_minutes - planned["likely_minutes"]) > 0.001:
        parts.append('<p class="runtime-note">教学预算已按保存的课程修订调整。活动工作量百分比使用当前目录分母，'
                     '不能直接与旧版百分比比较；原目标标准和能力证据保持独立。</p>')
    weekly = state.get("profile", {}).get("weekly_minutes")
    if numeric(weekly) and weekly > 0:
        parts.append('<p>按每周 ' + number(weekly) + ' 分钟估计，未完成活动约需 ' +
                     f'{remaining["min_minutes"] / weekly:.1f}–{remaining["max_minutes"] / weekly:.1f}' +
                     ' 个工作量学习周；按未完成活动估计，延迟验收窗口与实际日历安排另须满足。</p>')
    parts.append('</div><p class="section-note">课次完成以必做活动和完成复核为准；目录内未完成的可选活动仍计入剩余工作量。'
                 '目标达标另由独立、未见和延迟证据计算；'
                 '视频播放或语音通话不会自动增加掌握率。</p>')
    next_lesson = course.get("next_lesson")
    if next_lesson:
        parts.append('<div class="course-resume"><span>下次接续</span><strong>' + safe(next_lesson["title"]) +
                     '</strong><p>' + safe(next_lesson["outcome"]) + '</p>')
        cursor = next_lesson.get("resume_activity_id") or next(iter(next_lesson["remaining_activity_ids"]), None)
        if cursor:
            activity = next((a for a in next_lesson["activities"] if a["id"] == cursor), {})
            label = '活动断点：' if next_lesson.get("resume_activity_id") else '下一活动：'
            parts.append('<p>' + label + safe(activity.get("title", cursor)) + '</p>')
        parts.append('</div>')
    elif course.get("remaining_lessons") or any(l["remaining_activity_ids"] for l in course["lessons"]):
        parts.append('<p class="runtime-note">仍有未完成活动或课次复核，请按前置条件或延迟验收日期安排接续。</p>')
        if course.get("next_available_at"):
            parts.append('<p>下一课最早可进行时间：' + date(course["next_available_at"], tz) + '</p>')
    stage_mastery = {s["id"]: s for s in current_goal.get("stages", [])}
    status_names = {"planned": "未开始", "partial": "进行中", "paused": "已暂停", "completed": "已完成"}
    for stage in course["stages"]:
        parts.append('<details class="course-stage" open><summary>' + safe(stage["title"]) + '</summary>')
        evidence = stage_mastery.get(stage["id"])
        if evidence:
            parts.append('<p class="stage-evidence">本阶段已验证能力 ' + bar(evidence["mastery_pct"]) + '</p>')
        for unit in stage["units"]:
            parts.append('<div class="course-unit"><h3>' + safe(unit["title"]) + '<small> ' +
                         str(unit["completed_lessons"]) + '/' + str(unit["total_lessons"]) + ' 课</small></h3>')
            parts.append('<p><strong>单元目标</strong> ' + safe(unit["outcome"]) + '</p>')
            for lesson in unit["lessons"]:
                status = lesson["status"]
                parts.append('<details class="lesson-card ' + safe(status) + '"><summary><span class="lesson-order">' +
                             str(lesson["order"]) + '</span><span>' + safe(lesson["title"]) + '<small>' +
                             safe(lesson["id"]) + ' · ' + duration_range(lesson["budget"]) +
                             '</small></span><span class="lesson-status">' + status_names.get(status, safe(status)) + '</span></summary>')
                parts.append('<p><strong>本课产出</strong> ' + safe(lesson["outcome"]) + '</p>')
                parts.append('<p><strong>语言要点</strong> ' + safe('；'.join(lesson.get("language_targets", []))) + '</p>')
                parts.append('<h4>具体学习内容</h4>' + bullets(c["description"] for c in lesson["content"]))
                parts.append(table(("活动", "分钟", "任务说明", "本课记录"), [
                    (safe(a["title"]), number(a["minutes"]), safe(a["instructions"]),
                     "已记录" if a["id"] in lesson["completed_activity_ids"] else "待进行")
                    for a in lesson["activities"]]))
                parts.append('<p><strong>完成条件</strong> ' + safe(lesson["completion"]["rule"]) + '</p>')
                parts.append('<p><strong>验收安排</strong> ' + safe(lesson["assessment"]["task"]) +
                             '；' + safe(lesson["assessment"]["conditions"]) + '</p>')
                if lesson.get("available_at"):
                    parts.append('<p><strong>最早可进行时间</strong> ' + date(lesson["available_at"], tz) + '</p>')
                if lesson.get("media_slots"):
                    ready_bindings = lesson.get("material_bindings", [])
                    def media_status(slot):
                        ready = any(b.get("resolved_status") == "ready" and
                                    b.get("content_id") == slot.get("content_id") and
                                    (not b.get("media_id") or b["media_id"] == slot["id"])
                                    for b in ready_bindings)
                        return "已核验并绑定本课材料" if ready else {
                            "planned": "材料待制作或核对", "ready": "已登记材料来源"
                        }[slot["status"]]
                    parts.append('<p><strong>媒体安排</strong></p>' + bullets(
                        slot["objective"] + ' · ' + media_status(slot)
                        for slot in lesson["media_slots"]))
                parts.append('<p class="section-note">本课实际学习 ' + number(lesson["actual_minutes"]) +
                             ' 分钟；保留 ' + str(len(lesson["evidence_refs"])) + ' 项证据引用。</p></details>')
            parts.append('</div>')
        parts.append('</details>')
    plans = state.get("curriculum_plans", [])
    if len(plans) > 1:
        parts.append('<details><summary>课程版本记录</summary>' + table(("版本", "接受时间", "计划分钟", "变更原因"), [
            (safe(p["id"]), date(p.get("accepted_at"), tz), number(sum(l["budget"]["likely_minutes"] for l in p["lessons"])),
             safe(p.get("change", {}).get("reason", "首次课程")))
            for p in plans]) + '</details>')
    parts.append('<p class="section-note">本页是当前档案快照。换窗口后读取同一课程版本和课次事件；'
                 '目录、课序、课量变动须依据已接受的调整政策或明确新要求另存版本，旧目录保留。</p></section>')
    return ''.join(parts)


def adaptive_view(state, tz):
    from adaptive_learning import metrics as adaptive_metrics
    view = adaptive_metrics(state)
    opening = ('<section class="section-block adaptive-panel"><div class="section-heading"><div>'
               '<p class="eyebrow">ADAPTIVE TEACHING · CONTINUOUS MEMORY</p><h2>教学调整与学习排程</h2></div>'
               '<p>记录原因 · 保留已学 · 检查效果</p></div>')
    forecast = view.get("forecast")
    parts = [opening]
    if forecast is None:
        parts.append('<p class="empty-note">尚未保存课次排程。完成必要诊断并接受课程后，'
                     '教师依据每次可用时间分配活动；不会为展示而生成虚构课次。</p>')
    else:
        constraints = forecast["constraints"]
        stale = view.get("stale", False)
        parts.append('<div class="course-stats">')
        stats = [("每次学习上限", number(constraints["session_minutes"]) + ' 分钟'),
                 ("每周可用时间", number(constraints["weekly_minutes"]) + ' 分钟'),
                 ("本次预测学习会话", str(len(forecast["sessions"])) + ' 次'),
                 ("剩余活动工作量", number(forecast["remaining_minutes"]["likely_minutes"]) + ' 分钟')]
        for label, value in stats:
            parts.append('<div class="metric-card"><span>' + label + '</span><strong>' + safe(value) + '</strong></div>')
        parts.append('</div>')
        if stale:
            parts.append('<p class="runtime-note"><strong>排程待刷新。</strong>预测后已有新的学习或准备度记录，'
                         '下列安排保留为历史快照；教师须据当前断点重排再接续。</p>')
        elif forecast["status"] == "blocked":
            parts.append('<p class="runtime-note">部分活动需要补足前置能力、教师复核或重新拆分任务，'
                         '未把受阻活动强行塞入短课；完成支持后重新生成安排。</p>')
        parts.append('<p class="section-note">以下课次按当前目录的未完成活动分配，不改变逻辑课程编号。'
                     '条件课次须先满足前置任务或日期；工作量周数不是毕业日期。实际学习时间与掌握程度分别记录。</p>')
        lessons = {l["id"]: l for p in state.get("curriculum_plans", []) if p["id"] == forecast["plan_id"] for l in p["lessons"]}
        rows = []
        for session in forecast["sessions"]:
            blocks = []
            for block in session["blocks"]:
                lesson = lessons[block["lesson_id"]]
                activity = next(a for a in lesson["activities"] if a["id"] == block["activity_id"])
                blocks.append(lesson["title"] + ' / ' + activity["title"] + ' · ' + number(block["minutes"]) + ' 分钟' +
                              (' · 第 ' + str(block["part"]) + ' 段' if block["part"] > 1 else ''))
            rows.append((str(session["ordinal"]), number(session["minutes"]) + ' 分钟', safe('；'.join(blocks)),
                         '满足前置条件后' if any(b["conditional"] for b in session["blocks"]) else '按当前断点接续'))
        parts.append('<details open><summary>可接续课次 · ' + safe(forecast["id"]) + '</summary>' +
                     table(("次序", "时间", "学习任务", "条件"), rows) + '</details>')
        if forecast["excluded_lesson_ids"]:
            parts.append('<p>需先处理的课程：' + safe('、'.join(forecast["excluded_lesson_ids"])) + '</p>')
    labels = {"scaffold": "调整支架", "targeted_practice": "针对性练习", "reorder_future": "调整未来顺序",
              "reschedule": "调整课时安排", "recheck": "再次诊断", "escalate": "呈现取舍方案", "continue": "继续原路径"}
    if view["events"]:
        parts.append('<details><summary>教学调整记录 · ' + str(len(view["events"])) + ' 条</summary>' +
                     table(("时间", "动作", "原因", "后续核查"), [
                         (date(e["occurred_at"], tz), labels[e["action"]], safe(e["reason"]),
                          safe(e.get("outcome", e["review_after_ref"]))) for e in view["events"]]) + '</details>')
    if view["pending_follow_up_ids"]:
        parts.append('<p>待检查调整效果：' + str(len(view["pending_follow_up_ids"])) + ' 项。'
                     '一次完成或一次未通过都不会自动更改目标标准。</p>')
    parts.append('</section>')
    return ''.join(parts)


def goal_change_view(state, tz):
    """Show accepted intent and scope separately from unchanged learning facts."""
    from goal_management import metrics as goal_change_metrics
    view = goal_change_metrics(state)
    if view["status"] == "unchanged":
        return ""
    parts = ['<section class="section-block goal-change-panel"><div class="section-heading"><div>'
             '<p class="eyebrow">GOAL &amp; COURSE REVIEW</p><h2>目标与课程变更</h2></div>'
             '<p>旧成果保留 · 新范围单独计算</p></div>',
             '<p class="section-note">讨论中的方案不会改变当前学习目标。各版进度使用自己的能力与课程分母；'
             '退出范围不记为完成，原始作答、分数和实际投入不会被新计划覆盖。'
             '相容旧观察经复核后引用，历史总分不转作新目标成绩。</p>']
    labels = {"retained": "相容证据保留", "partial": "部分适用", "needs_check": "需要复查",
              "new": "新增要求", "out_of_scope": "退出当前范围"}
    kinds = {"goal_revision": "目标调整", "curriculum_restructure": "课程结构调整",
             "rollback": "恢复先前目标意向"}
    for revision in view["revisions"]:
        impact = revision["impact"]
        parts.append('<details open><summary>' + safe(kinds.get(revision["change_kind"], revision["change_kind"])) +
                     ' · ' + date(revision["accepted_at"], tz) + '</summary>')
        parts.append('<p><strong>' + safe(impact["old_goal_title"]) + '</strong> → <strong>' +
                     safe(impact["new_goal_title"]) + '</strong></p><p>' + safe(revision["reason"]) + '</p>')
        rows = [
            ("能力条目", str(impact["old_ability_count"]), str(impact["new_ability_count"])),
            ("逻辑课程", str(impact["old_lesson_count"]), str(impact["new_lesson_count"])),
            ("剩余预计分钟", number(impact["old_remaining_minutes"]["likely_minutes"]),
             number(impact["new_remaining_minutes"]["likely_minutes"])),
        ]
        parts.append(table(("范围与工作量", "修订前", "修订后"), rows))
        counts = impact.get("mapping_counts", {})
        parts.append('<p>' + '；'.join(label + ' ' + str(counts.get(key, 0)) + ' 项'
                                     for key, label in labels.items()) + '</p>')
        parts.append('<p>修订时累计实际投入：' + number(impact["original_actual_minutes"]) +
                     ' 分钟。可承接半课：' + str(len(impact["preserved_partial_lesson_ids"])) +
                     ' 项。当前进度按新范围计算；退出范围不等于完成。</p></details>')
    outstanding = [p for p in view["proposals"] if p["status"] != "accepted"]
    if outstanding:
        parts.append('<details><summary>讨论与待定方案 · ' + str(len(outstanding)) + ' 项</summary>' +
                     table(("方案", "拟定目标", "状态"), [
                         (safe(p["id"]), safe(p["impact"]["new_goal_title"]),
                          "已有新事实，需刷新影响" if p["status"] == "stale" else "尚未生效")
                         for p in outstanding]) + '</details>')
    parts.append('</section>')
    return ''.join(parts)


def target_assessment_view(report):
    """Lead with actual completed performance, then explain target gaps."""
    if not isinstance(report, dict) or report.get("status") == "awaiting_evidence":
        return ""
    score = report.get("score_pct")
    if not numeric(score) and not report.get("domains") and not report.get("outcomes"):
        return ""
    parts = ['<section class="section-block target-assessment"><div class="section-heading"><div>'
             '<p class="eyebrow">TARGET ASSESSMENT &amp; TEACHING</p><h2>目标测评成绩与补足路径</h2></div></div>',
             '<p>' + safe(report.get("goal_title") or "当前学习目标") + '</p>',
             '<div class="goal-metrics"><div class="metric-card"><span>' + safe(report.get("score_label", "已测成绩")) +
             '</span><strong>' + (percentage(score) + ' / 100' if numeric(score) else '已有分项见下表') + '</strong></div>',
             '<div class="metric-card"><span>本次成绩覆盖的目标权重</span><strong>' +
             (percentage(report.get("coverage_pct")) + '%' if numeric(report.get("coverage_pct")) else '按已测领域说明') + '</strong></div>']
    criterion = report.get("criterion_attainment_pct")
    if numeric(criterion):
        parts.append('<div class="metric-card"><span>本轮已证实达到标准的目标</span><strong>' + percentage(criterion) + '%</strong></div>')
    parts.append('</div>')
    if numeric(report.get("required_task_coverage_pct")):
        parts.append('<p>必要测评任务的已评分覆盖：' + percentage(report["required_task_coverage_pct"]) +
                     '%。' + ('本轮必要任务均已有成绩。' if report.get("required_tasks_complete") else
                              '仍有必要任务待取得证据；未加权的必要任务也必须完成，不能用其他高分抵消。') + '</p>')
    if numeric(report.get("earned_target_points")) and numeric(report.get("assessed_target_points")):
        parts.append('<p>实际获得 ' + percentage(report["earned_target_points"]) + ' 个加权分，已测部分满分 ' +
                     percentage(report["assessed_target_points"]) + '；换算为上述百分制成绩。尚未取得证据的部分另列，不妨碍交付已测结果。</p>')
    if report.get("weight_basis") == "posthoc_planning":
        parts.append('<p class="section-note">采用原始作答成绩与记录中的目标优先权重生成教学规划汇总；原始成绩保留。旧卷未事先建立完整的逐目标任务标准，具体补足安排仍依据原答说明。</p>')
    outcomes = report.get("outcomes", [])
    if outcomes:
        statuses = {"met": "本轮达到标准", "needs_teaching": "已有明确补足需要", "partial": "已有部分证据", "unmeasured": "待取得证据"}
        parts.append(table(("目标任务", "本次 / 100", "目标要求 / 100", "证据覆盖", "差距与下一步教学"), [
            (safe(row["title"]), percentage(row.get("score_pct")), percentage(row.get("target_percent")),
             percentage(row.get("coverage_pct")) + '%', safe(statuses.get(row["status"], row["status"])) + '。' + safe(row.get("next_teaching", "")))
            for row in outcomes]))
        parts.append('<p class="section-note">本轮达到标准、长期稳固掌握、上完课程分别记录。关键事实或必要条件未达标时，平均分不能掩盖该项缺口。</p>')
    domains = report.get("domains", [])
    if domains:
        parts.append(table(("已测领域", "原始成绩", "百分制", "目标权重", "证据说明"), [
            (safe(row["title"]), number(row.get("score")) + ' / ' + number(row.get("max_score")),
             percentage(row.get("score_pct")), percentage(row.get("weight", 0) * 100) + '%',
             safe(row.get("reason") or "已保存实际作答成绩")) for row in domains]))
    priorities = report.get("priorities", [])
    if priorities:
        parts.extend(('<h3>由证据导出的补足安排</h3>', table(("具体目标或困难", "先教什么、接着如何练"), [
            (safe(row.get("title") or row.get("gap") or row.get("domain")), safe(row.get("next_teaching", ""))) for row in priorities])))
    else:
        parts.append('<p>教师须把原答中的具体困难与课程逐项对应，展示为什么安排这些内容；分项百分比本身不能代替教案。</p>')
    parts.append('</section>')
    return ''.join(parts)


def education_view(state):
    from education_platform import metrics as education_metrics
    if not any(state.get(k) for k in ("teaching_courses", "teaching_sessions", "vocabulary_sessions")):
        return ""
    data = education_metrics(state)
    parts = ['<section class="section-block"><p class="eyebrow">LEARNING ROUTE</p><h2>教学、节点与接续</h2>']
    if data["courses"]:
        parts.append(table(("课程", "目标版本", "状态", "节点", "预计分钟"), [
            (safe(c["title"]), safe(c["goal_id"]), '已接受' if c["status"] == 'accepted' else '待审阅方案', str(c["nodes"]), number(c["planned_minutes"]))
            for c in data["courses"]]))
    parts.append('<p><strong>下一步：</strong>' + safe(data["next_step"]["reason"]) + '</p>')
    automation = data.get("teacher_automation", {})
    readiness = automation.get("readiness", {})
    coverage = readiness.get("coverage", [])
    if coverage:
        prepared = sum(bool(row["ready"]) for row in coverage)
        parts.append('<h3>全课程备课与媒体核验</h3><p>当前环境已核验 ' + str(prepared) + ' / ' + str(len(coverage)) +
                     ' 个节点；尚有 ' + str(automation.get("pending_teacher_work_count", 0)) + ' 项教师工作需要自动接续。材料准备比例不代表学员的能力进度。</p>')
        parts.append(table(("节点", "类型", "核验状态"), [(safe(row["node_id"]), safe(row["kind"]), '材料与媒体已核验' if row["ready"] else safe(row.get("issue") or '待核验')) for row in coverage]))
        parts.append('<p>未提供本地媒体目录时，报告保留媒体待核验状态；文件存在与学员实际听到分别确认。</p>')
    if data.get("course_evidence_updates"):
        parts.append('<p>设计课程之后已有新的测评或复核记录。旧教案保留其原证据；教师须依据当前结果说明哪些安排继续有效、哪些需要调整。</p>')
    if data.get("time_budget"):
        budget = data["time_budget"]
        parts.append('<p>当前尚未完成活动的预算约 ' + number(budget['remaining_planned_minutes']) + ' 分钟。' +
                     ('按每周 ' + number(budget['weekly_minutes']) + ' 分钟折算约 ' + number(budget['arithmetic_weeks']) + ' 周；' if budget.get('arithmetic_weeks') is not None else '') +
                     '保持检查的跨天间隔另计，新增补强后重新估计。实际多花的时间不直接冲减尚未完成的任务。</p>')
    if data["vocabulary"]:
        parts.append('<h3>独立词汇量测量</h3>')
        for item in data["vocabulary"]:
            result = item["report"]
            count = result["completion"]
            score = result["score"]
            estimate = result.get("quantity_estimate")
            is_core = result.get("protocol", "").startswith("ngsl-")
            name = 'NGSL 常用核心词表抽样测量' if is_core else 'VST 书面接受性词族测量'
            parts.append('<details open><summary>' + name + '</summary><p>已作答 ' + str(count['responded']) + ' / ' + str(count['planned']) +
                         ' 项；其中已评分 ' + str(count['scored']) + ' 项，待教师复核 ' + str(count['pending_ratings']) + ' 项。</p>')
            parts.append('<p><strong>已评分成绩：' + str(score['correct']) + ' / ' + str(score['out_of_scored']) +
                         '</strong>（' + percentage(score.get('percent_on_scored')) + ' / 100）。</p>')
            if estimate:
                unit = '个核心词条' if is_core else '个词族'
                parts.append('<p><strong>估计认识 ' + str(estimate['value']) + ' ' + unit + '</strong>。' +
                             ('估计范围为 NGSL 1.2 的 2,809 个核心词条。' if is_core else '按完整 140 题原计分方式，正确题数乘以 100。') + '</p>')
                interval = estimate.get('sampling_interval_95')
                if interval:
                    parts.append('<p>95% 抽样区间：' + str(interval[0]) + '–' + str(interval[1]) + ' 个核心词条；区间针对抽样误差，不包含评分误差。</p>')
                if is_core:
                    parts.append('<p>该词表抽样方案用于教学诊断；它不覆盖整部英语词汇，也尚未完成心理测量学验证。</p>')
                elif estimate.get('suitability') == 'below_recommended_range_use_lower_level_route':
                    parts.append('<p>本次结果低于原作者建议采用该工具的范围；保留数值，同时用较基础的词表诊断决定先教哪些词。</p>')
            else:
                parts.append('<p>已有作答成绩如上。完成本次冻结样本及待复核评分后，再给出词汇数量；查词、提示或提前接触答案的记录用于练习反馈。</p>')
            parts.append(table(("词汇频段", "已评分正确数", "已评分项数", "本段计划项数"), [
                (safe(row['label']), str(row['correct']), str(row['scored']), str(row['planned'])) for row in result['bands']]))
            parts.append('<p class="section-note">词条与词族是不同计数单位。书面认词、听懂词语和主动使用分别检查；这里没有把词汇数自动换算成整体 CEFR 等级。</p></details>')
    parts.append('</section>')
    return ''.join(parts)


def render_page(state, goals, verification_receipt=None, quality_review=None):
    tz = state["profile"].get("timezone", "UTC")
    parts = ['<div class="snapshot-meta"><p><strong>' + safe(state["profile"].get("display_name") or "学习者") +
             '</strong><span>学习档案快照</span></p><p>' + date(state["updated_at"], tz) +
             '<span>教学协议 ' + safe(state["protocol_version"]) + '</span></p></div>',
             save_status(state, tz, verification_receipt)]
    if check_timezone(tz)["status"] == "missing_data":
        parts.append('<p class="runtime-note">当前环境缺少时区数据。日期保留档案中的原始时区；复习排程需先补齐运行环境。</p>')
    from goal_assessment import report_for_state
    parts.append(target_assessment_view(report_for_state(state)))
    diagnostic = state.get("diagnostic")
    if not state.get("goal_versions") and isinstance(diagnostic, dict) and diagnostic:
        parts.append(diagnostic_view(diagnostic, tz))
    else:
        parts.append('<section class="section-block"><div class="section-heading"><div><p class="eyebrow">GOAL &amp; EVIDENCE</p>'
                     '<h2>目标与学习进展</h2></div><p>按已冻结目标与有效证据计算。</p></div>')
        for g in goals:
            parts.append(goal_view(g, g["goal_id"] == state["active_goal_id"], tz, state))
        parts.append('</section>')
        if isinstance(diagnostic, dict) and diagnostic:
            parts.append(diagnostic_view(diagnostic, tz, historical=True, active_goal_id=state.get("active_goal_id")))
        elif state.get("goal_versions"):
            parts.append(diagnostic_interpretation_view({}, tz))
    parts.append(curriculum_view(state, goals, tz))
    parts.append(goal_change_view(state, tz))
    parts.append(adaptive_view(state, tz))
    parts.append(education_view(state))
    parts.append(quality_view(state, tz, quality_review))
    if state["next_actions"]:
        parts.extend(('<section class="next-panel"><p class="eyebrow">NEXT SESSION</p><h2>下一步</h2>',
                      bullets(state["next_actions"][:3]), '</section>'))
    parts.append('<section class="section-block materials-panel"><div class="section-heading"><div>'
                 '<p class="eyebrow">PERSONAL KNOWLEDGE</p><h2>个人学习资料</h2></div>'
                 '<p>只统计已经归档的学习条目。</p></div><div class="material-grid">')
    for kind, label in MATERIALS.items():
        items = [item for item in state["learning_items"] if item.get("type") == kind]
        parts.append(f'<details class="material-card"><summary><span>{label}</span><strong>{len(items)} <small>条</small></strong></summary>')
        if items:
            rows = [(safe(item.get("text") or item["id"]), safe(item.get("meaning") or "待补充")) for item in items]
            parts.append(table(("学习内容", "释义或纠正说明"), rows))
        else:
            parts.append('<p class="empty-note">尚无记录，等待整理入库。</p>')
        parts.append('</details>')
    parts.append('</div><p class="section-note">条目为 0 表示尚未整理入库，不表示没有生词或已经掌握。</p></section>')
    template = Path(__file__).resolve().parent.parent / "assets" / "dashboard-template.html"
    return template.read_text(encoding="utf-8").replace("{{DASHBOARD_CONTENT}}", "\n".join(parts))
