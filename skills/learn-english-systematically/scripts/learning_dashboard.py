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


def goal_view(g, active, tz):
    gid = g["goal_id"]
    if not gid:
        return "<h2>总体目标待设定</h2><p>听、说、读、写均待测。设定目标后开始初测。</p>"
    opened = " open" if active else ""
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
                    for k, label in SKILLS.items()]),
             '<p>各分项按所列日期保留最近完整有效表现；本轮综合只使用本轮同一份测评的分数。</p>',
             f'<p>本目标综合表现　初测 {number(g["baseline_score"])}，最新一轮 {number(g["current_score"])}。</p>']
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
        status = "已完成" if block else "待测"
        if values:
            correct, total, pct = values
            result = f'<strong>{percentage(pct)}<small>%</small></strong><span>{correct:g} / {total:g}</span>'
            meter = f'<progress value="{pct:.5f}" max="100" aria-label="{label}本次得分率"></progress>'
        else:
            result = '<strong class="untested">' + ("分数待核对" if block else "待测") + '</strong><span>' + (
                "已保存完成记录" if block else "尚无完整初测记录") + '</span>'
            meter = '<div class="empty-meter" aria-hidden="true"></div>'
        cards.append(f'<article class="domain-card {"completed" if block else "not-tested"}">'
                     f'<div class="domain-top"><h3>{label}</h3><span class="domain-state">{status}</span></div>'
                     '<div class="domain-score">' + result + '</div>' + meter + '</article>')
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


def response_evidence(block, index):
    responses = block.get("responses", [])
    responses = [r for r in responses if isinstance(r, dict)] if isinstance(responses, list) else []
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
        identifier = response.get("item_id") or f"题目 {position}"
        result = f'{scored:g} / {maximum:g}' if known else '评分待核对'
        details = '<p><b>评分记录</b>　' + labels[outcome] + ' · ' + result + '</p>'
        if "critical_fact_pass" in response:
            fact = response["critical_fact_pass"]
            details += '<p><b>关键事实检查</b>　' + ("通过" if fact is True else "未通过" if fact is False else "待核对") + '</p>'
        if note:
            details += '<p><b>作答时备注</b>　' + safe(note) + '</p>'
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


def diagnostic_view(diagnostic, tz):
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
    headline = newest_label + "初测已完成" if newest else "从第一份证据开始"
    parts = ['<section class="hero"><div class="hero-copy"><p class="eyebrow"><span class="signal-dot"></span> INITIAL ASSESSMENT</p>',
             '<h2>初测进行中</h2><p class="hero-headline">' + safe(headline) + '</p>']
    if intent.get("summary"):
        parts.append('<p class="goal-intent"><span>学习目标意向</span>' + safe(intent["summary"]) + '</p>')
    parts.append('<p class="hero-note">已完成的诊断记录继续保留；正式课程目标、阶段和单元将在诊断后冻结。</p>')
    parts.append('<div class="hero-stats"><div><span>初测领域完成数</span><strong>' + str(len(current)) +
                 ' <small>/ 5</small></strong></div><div><span>下一项</span><strong class="text-stat">' +
                 safe(DOMAINS.get(next_domain, "核对诊断完整性")) + '</strong></div><div><span>正式课程</span>'
                 '<strong class="text-stat">待冻结</strong></div></div></div>')
    parts.append('<div class="hero-visual"><p class="visual-label">' + safe(newest_label) + (' · 最近完成' if newest else ' · 等待记录') + '</p>' +
                 score_ring(score_values(newest.get("score")) if newest else None, newest_label, pending=newest is None) +
                 '<p class="visual-foot">单次初测结果<br>不代表总体目标达成率</p></div></section>')
    parts.extend(('<section class="section-block" aria-labelledby="domain-title"><div class="section-heading">'
                  '<div><p class="eyebrow">ASSESSMENT MAP</p><h2 id="domain-title">初测全景</h2></div>'
                  '<p>待测保留为空；已有分数按原记录呈现。</p></div>', domain_cards(current),
                  '<p class="section-note">以上为初测领域的完成记录，不是课程完成率。尚未测评的能力不按零分处理。</p></section>'))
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
        parts.append('</div><p class="section-note">分项反映本次样本表现。不同分项的题数与难度可能不同，单次结果不用于推断持续提升。</p>')
        responses = block.get("responses", [])
        fact_checks = [r["critical_fact_pass"] for r in responses if isinstance(r, dict) and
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
            recorded = (safe(score["correct"]) + ' / ' + safe(score["total"])) if 'correct' in score and 'total' in score else '见原始记录'
            label = DOMAINS.get(canonical_domain(block), "诊断小块")
            rows.append((safe(label), recorded, date(block.get("occurred_at"), tz), safe(block.get("form_id", ""))))
        parts.extend(('<details class="source-records"><summary>已保存的初测小块 · 原始记录索引</summary>',
                      table(("项目", "原记录结果", "作答时间", "试卷编号"), rows),
                      '<p class="muted">以上沿用已保存结果，不代表全部初测完成，也不据此推定听说能力。</p></details>'))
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


def render_page(state, goals, verification_receipt=None, quality_review=None):
    tz = state["profile"].get("timezone", "UTC")
    parts = ['<div class="snapshot-meta"><p><strong>' + safe(state["profile"].get("display_name") or "学习者") +
             '</strong><span>学习档案快照</span></p><p>' + date(state["updated_at"], tz) +
             '<span>教学协议 ' + safe(state["protocol_version"]) + '</span></p></div>',
             save_status(state, tz, verification_receipt)]
    if check_timezone(tz)["status"] == "missing_data":
        parts.append('<p class="runtime-note">当前环境缺少时区数据。日期保留档案中的原始时区；复习排程需先补齐运行环境。</p>')
    diagnostic = state.get("diagnostic")
    if not state.get("goal_versions") and isinstance(diagnostic, dict) and diagnostic:
        parts.append(diagnostic_view(diagnostic, tz))
    else:
        parts.append('<section class="section-block"><div class="section-heading"><div><p class="eyebrow">GOAL &amp; EVIDENCE</p>'
                     '<h2>目标与学习进展</h2></div><p>按已冻结目标与有效证据计算。</p></div>')
        for g in goals:
            parts.append(goal_view(g, g["goal_id"] == state["active_goal_id"], tz))
        parts.append('</section>')
    parts.append(curriculum_view(state, goals, tz))
    parts.append(goal_change_view(state, tz))
    parts.append(adaptive_view(state, tz))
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
