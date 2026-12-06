#!/usr/bin/env python3
"""Local vocabulary measurement: licensed NGSL sampling and imported full VST.

The learner packet never contains keys. A session binds its bank and protocol,
keeps first responses, and produces a reproducible report without writing an
English-learning profile. Numerical estimates describe the named construct.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import html
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import random
import re
import secrets
import sys
from datetime import datetime, timezone
import urllib.request


VERSION = "1.0.0"
NGSL_BANK = Path(__file__).resolve().parents[1] / "assets" / "vocabulary-ngsl-1.2.json"
VST_URL = "https://www.lextutor.ca/tests/vst/"
VST_AUTHOR_KEY_URL = "https://www.wgtn.ac.nz/lals/media/files/2016/september/fourteen-thousand-vocabulary-size-test-answers.pdf"
# Normalized complete 140-item text/options plus reviewed answer keys, 2026-12-06.
# A changed public source must be reviewed; time stamps in its HTML may vary.
VST_REVIEWED_ITEMSET_SHA256 = "ce8d2d4714135725de8fe53d5be498401a4278c515f38d0f6b0b876b528bf6e7"
PROTOCOLS = {"ngsl_meaning_recall": "ngsl-stratified-recall-1.0.0",
             "vst14_mcq": "vst14-full-mcq-1.0.0"}
RECALL_RUBRIC = {
    "id": "ordinary-meaning-recall-1.0.0",
    "pass": "A correct ordinary meaning, accurate translation, or unambiguous explanation of ordinary use; minor spelling/grammar mistakes do not matter.",
    "fail": "An incorrect meaning, vague familiarity without meaning, an unrelated example, or explicit unknown.",
    "alternate_senses": "Accept an ordinary valid sense even when it differs from the reference definition; cite the sense and an independent dictionary source in the rating.",
    "independence": "No dictionary, translation tool, hint, or corrective feedback during measurement. Teach and explain after the planned session has ended.",
    "unit": "One NGSL headword counts once; inflections, meanings and derivatives are not added as separate known items.",
}


class VocabularyError(ValueError):
    """A malformed bank, unbound response, or invalid measurement request."""


def canonical_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise VocabularyError(f"{name} must be non-empty text")
    return value.strip()


def _integer(value, name, minimum=0):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise VocabularyError(f"{name} must be an integer >= {minimum}")
    return value


def validate_bank(bank):
    if not isinstance(bank, dict) or bank.get("schema") != "vocabulary-bank-1.0":
        raise VocabularyError("unsupported vocabulary bank schema")
    kind = bank.get("kind")
    if kind not in PROTOCOLS:
        raise VocabularyError("unsupported vocabulary instrument")
    for key in ("bank_id", "version", "construct", "unit", "attribution"):
        _text(bank.get(key), key)
    sources = bank.get("sources")
    if not isinstance(sources, list) or not sources:
        raise VocabularyError("bank requires source provenance")
    for source in sources:
        _text(source.get("url"), "source URL")
        if not re.fullmatch(r"[a-f0-9]{64}", source.get("sha256", "")):
            raise VocabularyError("source must carry its original-byte SHA-256")
    items = bank.get("items")
    bands = bank.get("bands")
    if not isinstance(items, list) or not items or not isinstance(bands, list) or not bands:
        raise VocabularyError("bank requires items and bands")
    band_map = {}
    for band in bands:
        band_id = _text(band.get("id"), "band id")
        if band_id in band_map:
            raise VocabularyError("duplicate band id")
        _integer(band.get("population"), "band population", 1)
        band_map[band_id] = band
    seen, counts = set(), {b: 0 for b in band_map}
    for item in items:
        item_id = _text(item.get("id"), "item id")
        if item_id in seen or item.get("band") not in band_map:
            raise VocabularyError("duplicate item or unknown band")
        seen.add(item_id)
        counts[item["band"]] += 1
        _text(item.get("word"), "word")
        if kind == "ngsl_meaning_recall":
            _text(item.get("reference_definition"), "reference definition")
        else:
            _text(item.get("stem"), "stem")
            if set(item.get("options", {})) != set("abcd"):
                raise VocabularyError("VST requires exactly four labeled choices")
            for option in item["options"].values():
                _text(option, "choice")
            if item.get("answer") not in list("abcd"):
                raise VocabularyError("invalid VST answer")
    if kind == "ngsl_meaning_recall":
        if any(counts[b] != band_map[b]["population"] for b in counts):
            raise VocabularyError("NGSL sampling requires every population member, not a convenience item bank")
        if bank.get("population") != len(items):
            raise VocabularyError("NGSL population does not match the complete list")
    else:
        if len(items) != 140 or len(bands) != 14 or any(v != 10 for v in counts.values()):
            raise VocabularyError("full VST14 must retain all 140 items, 10 in each of 14 bands")
        if bank.get("population") != 14000 or any(b["population"] != 1000 for b in bands):
            raise VocabularyError("VST14 represents exactly 14,000 word families")
    return {"valid": True, "bank_sha256": digest(bank), "items": len(items),
            "population": bank["population"], "kind": kind}


def load_bank(path=None):
    bank = json.loads(Path(path or NGSL_BANK).read_text(encoding="utf-8"))
    validate_bank(bank)
    return bank


def load_bank_for_session(session, bank_records=()):
    """Resolve the frozen bank without network or absolute-path assumptions.

    The main private archive may carry imported banks as append-only records
    whose ``payload`` is the complete bank. Bundled licensed NGSL needs no copy.
    """
    built_in = load_bank()
    if session.get("bank_sha256") == digest(built_in):
        return built_in
    matches = []
    for record in bank_records:
        candidate = record.get("payload", record) if isinstance(record, dict) else None
        if isinstance(candidate, dict) and digest(candidate) == session.get("bank_sha256"):
            validate_bank(candidate)
            matches.append(candidate)
    if not matches:
        raise VocabularyError("exact frozen bank is unavailable; restore its private archive bank record")
    return copy.deepcopy(matches[0])


def start_session(bank, learner_id, *, seed=None, sample_per_band=20,
                  session_id=None, started_at=None, conditions=None):
    validation = validate_bank(bank)
    _text(learner_id, "learner_id")
    if seed is None:
        seed = secrets.randbits(63)
    _integer(seed, "seed")
    kind = bank["kind"]
    if kind == "ngsl_meaning_recall":
        _integer(sample_per_band, "sample_per_band", 5)
        rng = random.Random(seed)
        samples = []
        for band in bank["bands"]:
            candidates = [i["id"] for i in bank["items"] if i["band"] == band["id"]]
            if sample_per_band > len(candidates):
                raise VocabularyError("sample exceeds a stratum population")
            samples.append(rng.sample(candidates, sample_per_band))
        # Every block samples all strata. Sampling is fixed before seeing answers.
        selected = [sample[row] for row in range(sample_per_band) for sample in samples]
    else:
        selected = [i["id"] for i in bank["items"]]
    if conditions is not None and not isinstance(conditions, dict):
        raise VocabularyError("conditions must be an object")
    session = {
        "schema": "vocabulary-session-1.0", "session_id": session_id or "vocab-" + secrets.token_hex(8),
        "learner_id": learner_id, "started_at": started_at or now(),
        "bank_id": bank["bank_id"], "bank_version": bank["version"],
        "bank_sha256": validation["bank_sha256"], "kind": kind,
        "protocol": PROTOCOLS[kind], "seed": seed,
        "selection_method": "stratified_simple_random_without_replacement" if kind == "ngsl_meaning_recall" else "full_published_form_in_source_order",
        "planned_item_ids": selected,
        "rubric": copy.deepcopy(RECALL_RUBRIC) if kind == "ngsl_meaning_recall" else {"id": "source-answer-key-1.0.0", "scoring": "one per correct item; full raw score multiplied by 100; no undocumented guessing correction"},
        "conditions": copy.deepcopy(conditions or {"independence": "not_confirmed", "mode": "diagnostic"}),
        "responses": [], "ratings": [],
    }
    session["plan_sha256"] = _plan_digest(session)
    return session


def _plan_digest(session):
    return digest({k: v for k, v in session.items()
                   if k not in {"plan_sha256", "responses", "ratings"}})


def validate_session(session, bank):
    validate_bank(bank)
    if session.get("schema") != "vocabulary-session-1.0":
        raise VocabularyError("unsupported session schema")
    if session.get("bank_sha256") != digest(bank):
        raise VocabularyError("bank changed; restore the exact frozen bank")
    if session.get("plan_sha256") != _plan_digest(session):
        raise VocabularyError("frozen vocabulary plan changed")
    if session.get("protocol") != PROTOCOLS[bank["kind"]] or session.get("kind") != bank["kind"]:
        raise VocabularyError("instrument protocol mismatch")
    if session.get("bank_id") != bank["bank_id"] or session.get("bank_version") != bank["version"]:
        raise VocabularyError("bank identity mismatch")
    for field in ("session_id", "learner_id", "started_at"):
        _text(session.get(field), field)
    selected = session.get("planned_item_ids", [])
    item_map = {i["id"]: i for i in bank["items"]}
    if not isinstance(selected, list) or not selected or len(selected) != len(set(selected)) or any(i not in item_map for i in selected):
        raise VocabularyError("invalid frozen item selection")
    if bank["kind"] == "vst14_mcq" and selected != [i["id"] for i in bank["items"]]:
        raise VocabularyError("VST must use the entire original form")
    if bank["kind"] == "ngsl_meaning_recall":
        if session.get("rubric") != RECALL_RUBRIC:
            raise VocabularyError("recall measurement requires the frozen meaning rubric")
        counts = [sum(item_map[i]["band"] == b["id"] for i in selected) for b in bank["bands"]]
        if len(set(counts)) != 1 or counts[0] < 5:
            raise VocabularyError("recall sample must include the same planned number, at least five, from every stratum")
        _integer(session.get("seed"), "seed")
        rng = random.Random(session["seed"])
        samples = [rng.sample([i["id"] for i in bank["items"] if i["band"] == b["id"]], counts[0])
                   for b in bank["bands"]]
        expected = [sample[row] for row in range(counts[0]) for sample in samples]
        if selected != expected or session.get("selection_method") != "stratified_simple_random_without_replacement":
            raise VocabularyError("selected items are not the recorded random stratified draw")
    conditions = session.get("conditions")
    if not isinstance(conditions, dict):
        raise VocabularyError("conditions must be an object")
    for key in ("dictionary_used", "translation_used", "help_used", "prior_exposure"):
        if key in conditions and type(conditions[key]) is not bool:
            raise VocabularyError(f"condition {key} must be Boolean")
    responses = session.get("responses")
    ratings = session.get("ratings")
    if not isinstance(responses, list) or not isinstance(ratings, list):
        raise VocabularyError("responses and ratings must be lists")
    if len(responses) > len(selected):
        raise VocabularyError("too many responses")
    for index, response in enumerate(responses):
        if response.get("item_id") != selected[index]:
            raise VocabularyError("responses must preserve the planned order and first response")
        if type(response.get("unknown")) is not bool:
            raise VocabularyError("unknown must be Boolean")
        _text(response.get("responded_at"), "responded_at")
        if response.get("assistance") not in {"none", "dictionary", "translation", "hint", "other"}:
            raise VocabularyError("invalid response assistance condition")
        if response.get("response_sha256") != digest({k: v for k, v in response.items() if k != "response_sha256"}):
            raise VocabularyError("response bytes changed")
        if not response["unknown"]:
            _text(response.get("answer"), "answer")
            if bank["kind"] == "vst14_mcq" and response["answer"] not in list("abcd"):
                raise VocabularyError("invalid multiple-choice response")
        elif response.get("answer") != "":
            raise VocabularyError("unknown cannot also carry an answer")
    response_map = {r["item_id"]: r for r in responses}
    rated = set()
    for rating in ratings:
        item_id = rating.get("item_id")
        if item_id in rated or item_id not in response_map:
            raise VocabularyError("duplicate rating or rating without response")
        if type(rating.get("correct")) is not bool:
            raise VocabularyError("correct must be Boolean")
        if rating.get("response_sha256") != response_map[item_id]["response_sha256"]:
            raise VocabularyError("rating is not bound to the original response")
        for field in ("rater", "rationale", "rated_at"):
            _text(rating.get(field), field)
        if rating.get("rubric_id") != session["rubric"]["id"]:
            raise VocabularyError("rating rubric changed")
        rated.add(item_id)
    return {"valid": True, "responded": len(responses), "planned": len(selected)}


def next_items(session, bank, count=5):
    validate_session(session, bank)
    _integer(count, "count", 1)
    lookup = {i["id"]: i for i in bank["items"]}
    pending = session["planned_item_ids"][len(session["responses"]):][:count]
    items = []
    for item_id in pending:
        source = lookup[item_id]
        learner = {"id": item_id, "word": source["word"]}
        if bank["kind"] == "vst14_mcq":
            learner.update({"stem": source["stem"], "options": copy.deepcopy(source["options"])})
        else:
            learner["prompt"] = "说明这个词的一个常用含义，或解释它在一个普通句子中的用法。可用熟悉的语言；不会就选择“不知道”。"
        items.append(learner)
    return {"session_id": session["session_id"], "bank_sha256": session["bank_sha256"],
            "plan_sha256": session["plan_sha256"], "base_session_sha256": digest(session),
            "completed_responses": len(session["responses"]), "planned": len(session["planned_item_ids"]),
            "instructions": "这是单独的词汇测量；请独立完成，不查词、不翻译搜索、不接受提示。可以暂停；完成本次计划后再给答案讲解。它不替代正式课程教学。",
            "items": items}


def record_response(session, bank, item_id, answer="", *, unknown=False,
                    responded_at=None, assistance="none"):
    validate_session(session, bank)
    if type(unknown) is not bool or assistance not in {"none", "dictionary", "translation", "hint", "other"}:
        raise VocabularyError("invalid response conditions")
    expected = session["planned_item_ids"][len(session["responses"]):]
    if not expected or item_id != expected[0]:
        raise VocabularyError("answer the next planned item; prior answers are immutable")
    if not isinstance(answer, str):
        raise VocabularyError("answer must be text")
    answer = "" if unknown else _text(answer, "answer")
    if not unknown and bank["kind"] == "vst14_mcq":
        answer = answer.lower()
        if answer not in list("abcd"):
            raise VocabularyError("choose a, b, c, d, or explicitly unknown")
    result = copy.deepcopy(session)
    response = {"item_id": item_id, "answer": answer, "unknown": unknown,
                "responded_at": responded_at or now(), "assistance": assistance}
    response["response_sha256"] = digest(response)
    result["responses"].append(response)
    return result


def rate_response(session, bank, item_id, correct, *, rater, rationale,
                  alternate_sense_source=None, rated_at=None):
    validate_session(session, bank)
    if bank["kind"] != "ngsl_meaning_recall":
        raise VocabularyError("VST is scored from its frozen key, not a later teacher rating")
    if type(correct) is not bool:
        raise VocabularyError("correct must be Boolean")
    responses = {r["item_id"]: r for r in session["responses"]}
    if item_id not in responses or responses[item_id]["unknown"]:
        raise VocabularyError("rate an actual non-unknown response")
    if any(r["item_id"] == item_id for r in session["ratings"]):
        raise VocabularyError("first rating is immutable; retain any later review separately")
    rating = {"item_id": item_id, "correct": correct,
              "rater": _text(rater, "rater"), "rationale": _text(rationale, "rationale"),
              "rated_at": rated_at or now(), "rubric_id": session["rubric"]["id"],
              "response_sha256": responses[item_id]["response_sha256"]}
    if alternate_sense_source is not None:
        rating["alternate_sense_source"] = _text(alternate_sense_source, "alternate sense source")
    result = copy.deepcopy(session)
    result["ratings"].append(rating)
    return result


def session_binding(session):
    """Small binding for a batch; the complete checkpoint stays on disk."""
    return {key: session[key] for key in ("session_id", "bank_sha256", "plan_sha256")} | {
        "base_session_sha256": digest(session)}


def _batch_rows(session, bank, bundle, schema, field):
    validate_session(session, bank)
    if not isinstance(bundle, dict) or bundle.get("schema") != schema:
        raise VocabularyError("unsupported " + field + " batch schema")
    if any(bundle.get(key) != value for key, value in session_binding(session).items()):
        raise VocabularyError("batch belongs to a different or stale session, plan or bank")
    rows = bundle.get(field)
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        raise VocabularyError(field + " batch must contain a non-empty list of objects")
    return rows


def record_responses(session, bank, bundle):
    """Append one real answer block atomically, retaining all first-answer rules.

    Unlike browser import, ``responses`` contains only the new block. The input
    session is never changed; the CLI creates its output only after every row
    passes the existing record_response validation.
    """
    rows = _batch_rows(session, bank, bundle, "vocabulary-response-batch-1.0", "responses")
    result = copy.deepcopy(session)
    for row in rows:
        result = record_response(result, bank, row.get("item_id"), row.get("answer", ""),
                                 unknown=row.get("unknown", False),
                                 responded_at=row.get("responded_at"),
                                 assistance=row.get("assistance", "none"))
    validate_session(result, bank)
    return result


def rate_responses(session, bank, bundle):
    """Append actual per-answer semantic judgments, never infer missing ratings.

    The batch binds the exact source session, including each original answer
    hash. A shared named rater reduces repetition; each answer still requires
    its own Boolean judgment and evidence-based rationale. Original rating
    records retain their per-answer hashes and all existing rubric fields.
    """
    rows = _batch_rows(session, bank, bundle, "vocabulary-rating-batch-1.0", "ratings")
    rater = _text(bundle.get("rater"), "rater")
    result = copy.deepcopy(session)
    for row in rows:
        result = rate_response(result, bank, row.get("item_id"), row.get("correct"),
                               rater=rater, rationale=row.get("rationale"),
                               alternate_sense_source=row.get("alternate_sense_source"),
                               rated_at=row.get("rated_at"))
    validate_session(result, bank)
    return result


def _logchoose(n, k):
    if k < 0 or k > n:
        return float("-inf")
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def _hypergeom_tail(N, K, n, k, upper):
    low, high = max(0, n - (N - K)), min(n, K)
    low, high = (max(low, k), high) if upper else (low, min(high, k))
    if low > high:
        return 0.0
    den = _logchoose(N, n)
    return min(1.0, sum(math.exp(_logchoose(K, x) + _logchoose(N - K, n - x) - den)
                        for x in range(low, high + 1)))


def finite_population_interval(N, n, successes, alpha=0.05):
    """Exact equal-tail inversion of Hypergeometric(N,K,n), inclusive integer K.

    At 0/n and n/n the interval does not collapse unless the entire population
    was examined. Across strata we apply Bonferroni before summing bounds.
    """
    _integer(N, "population", 1)
    _integer(n, "sample", 1)
    _integer(successes, "successes")
    if n > N or successes > n or not 0 < alpha < 1:
        raise VocabularyError("invalid finite-population interval inputs")
    lo, hi = successes, N - n + successes
    # P(X >= observed | K) increases in K.
    left, right = lo, hi
    while left < right:
        mid = (left + right) // 2
        if _hypergeom_tail(N, mid, n, successes, True) >= alpha / 2:
            right = mid
        else:
            left = mid + 1
    lower = left
    # P(X <= observed | K) decreases in K.
    left, right = lo, hi
    while left < right:
        mid = (left + right + 1) // 2
        if _hypergeom_tail(N, mid, n, successes, False) >= alpha / 2:
            left = mid
        else:
            right = mid - 1
    return [lower, left]


def score_session(session, bank):
    validate_session(session, bank)
    items = {i["id"]: i for i in bank["items"]}
    ratings = {r["item_id"]: r for r in session["ratings"]}
    rows = []
    for response in session["responses"]:
        item = items[response["item_id"]]
        if response["unknown"]:
            correct = False
        elif bank["kind"] == "vst14_mcq":
            correct = response["answer"] == item["answer"]
        else:
            correct = ratings.get(item["id"], {}).get("correct")
        rows.append({"item_id": item["id"], "band": item["band"], "correct": correct,
                     "explicit_unknown": response["unknown"],
                     "response_sha256": response["response_sha256"],
                     "assistance": response["assistance"]})
    scored = [r for r in rows if r["correct"] is not None]
    correct = sum(r["correct"] for r in scored)
    complete = len(scored) == len(session["planned_item_ids"])
    bad_conditions = session["conditions"].get("mode") == "practice" or any(r["assistance"] != "none" for r in rows) or any(
        session["conditions"].get(k) is True for k in ("dictionary_used", "translation_used", "help_used", "prior_exposure"))
    bands = []
    for band in bank["bands"]:
        band_scores = [r for r in scored if r["band"] == band["id"]]
        bands.append({"band": band["id"], "label": band.get("label", band["id"]),
                      "population": band["population"], "correct": sum(r["correct"] for r in band_scores),
                      "scored": len(band_scores),
                      "planned": sum(items[i]["band"] == band["id"] for i in session["planned_item_ids"]),
                      "percent_on_scored": round(100 * sum(r["correct"] for r in band_scores) / len(band_scores), 1) if band_scores else None})
    estimate = None
    limits = ["This measures written receptive vocabulary under the named response format, not aural or productive vocabulary, speaking ability, or an overall CEFR level.",
              "A count in one word list or one counting unit cannot be added to, or directly compared with, a count from another instrument.",
              "A pause is not a zero. Unanswered items and unreviewed recall answers remain pending."]
    if complete and not bad_conditions:
        if bank["kind"] == "ngsl_meaning_recall":
            total = 0.0
            lower, upper = 0, 0
            for band in bands:
                estimated = band["population"] * band["correct"] / band["scored"]
                interval = finite_population_interval(band["population"], band["scored"], band["correct"], 0.05 / len(bands))
                band.update({"estimated_known": round(estimated, 1), "simultaneous_sampling_interval": interval})
                total += estimated
                lower += interval[0]
                upper += interval[1]
            estimate = {"value": round(total), "unit": bank["unit"],
                        "population": bank["population"], "scope": "Within the complete NGSL 1.2 ranked core list only; not total English vocabulary",
                        "method": "sum of stratum population * observed meaning-recall proportion",
                        "sampling_interval_95": [lower, upper],
                        "interval_method": "Exact hypergeometric inversion per stratum; Bonferroni simultaneous 95% coverage; summed integer bounds",
                        "validation_status": "developmental measurement protocol; the sampling mathematics is specified, but this local recall instrument has not been psychometrically validated",
                        "independence_status": session["conditions"].get("independence", "not_confirmed")}
            limits.extend(["The interval covers random-sampling uncertainty conditional on accurate binary ratings. It does not cover meaning ambiguity, rater error, exposure, or lack of independent work.",
                           "Reference definitions are anchors, not exhaustive senses. A teacher must inspect the original answer before assigning each non-unknown recall rating.",
                           "The 52 supplementary unranked words and vocabulary outside the 2,809 ranked core headwords are outside this estimate."])
        else:
            estimate = {"value": correct * 100, "unit": bank["unit"], "population": 14000,
                        "scope": "VST14 written receptive word-family estimate",
                        "method": "published VST14 raw correct score multiplied by 100",
                        "sampling_interval_95": None,
                        "interval_method": "No individual calibrated error interval is supplied by this adapter; none is fabricated",
                        "validation_status": "research-instrument scoring; exact imported digital source and conditions shown separately",
                        "independence_status": session["conditions"].get("independence", "not_confirmed"),
                        "suitability": "below_recommended_range_use_lower_level_route" if correct * 100 < 5000 else "interpret_with_instrument_conditions"}
            limits.extend(["Full VST14 is not the recommended placement instrument for learners below about 5,000 words in the author's current guidance; retain the numerical result but use a suitable lower-level diagnosis for teaching decisions.",
                           "Four-choice guessing can inflate this raw estimate; blind random guessing averages 35/140 (3,500 word families). This is a method limitation, not a claim that this learner guessed.",
                           "The web form has wording differences from the paper form. Its imported source hash is retained; no independent validation of this digital adapter is claimed."])
    if not complete:
        quantity_reason = "Complete the frozen sample and any pending teacher ratings; already scored responses are reported now. Do not extrapolate a convenience subset."
    elif bad_conditions:
        quantity_reason = "Observed responses are reported, but known assistance or prior exposure prevents an independent vocabulary-size interpretation. Preserve these as supported/practice performance."
    else:
        quantity_reason = None
    report = {"schema": "vocabulary-report-1.0", "engine_version": VERSION,
              "session_id": session["session_id"], "learner_id": session["learner_id"],
              "bank_id": bank["bank_id"], "bank_version": bank["version"],
              "bank_sha256": digest(bank), "session_sha256": digest(session),
              "protocol": session["protocol"], "construct": bank["construct"],
              "unit": bank["unit"], "conditions": copy.deepcopy(session["conditions"]),
              "completion": {"planned": len(session["planned_item_ids"]), "responded": len(rows),
                             "scored": len(scored), "pending_ratings": len(rows) - len(scored), "complete": complete},
              "score": {"correct": correct, "out_of_scored": len(scored),
                        "percent_on_scored": round(100 * correct / len(scored), 1) if scored else None,
                        "label": "已评分词汇测量成绩；未测和待复核项目不记零分"},
              "quantity_estimate": estimate, "quantity_pending_reason": quantity_reason,
              "bands": bands, "response_evidence": rows,
              "observed_strengths": [{"item_id": r["item_id"], "word": items[r["item_id"]]["word"],
                                      "band": r["band"], "evidence": r["response_sha256"]}
                                     for r in scored if r["correct"]],
              "observed_gaps": [{"item_id": r["item_id"], "word": items[r["item_id"]]["word"],
                                 "band": r["band"], "evidence": r["response_sha256"]}
                                for r in scored if not r["correct"]],
              "teaching_next_step": "After this measurement is finished, prioritize observed unfamiliar high-frequency words relevant to the learner's goal; teach meanings, useful chunks, an audio model and examples before supported practice. Verify transfer in new tasks rather than claiming these word counts alone achieve the goal.",
              "cefr_level": None, "cefr_explanation": "No global CEFR conversion is made from a vocabulary count.",
              "attribution": bank["attribution"], "sources": copy.deepcopy(bank["sources"]),
              "limitations": limits}
    report["report_sha256"] = digest(report)
    return report


def teacher_review_packet(session, bank, *, limit=None, compact=False):
    """PRIVATE teacher view; caller must never display this during the test."""
    validate_session(session, bank)
    if bank["kind"] != "ngsl_meaning_recall":
        raise VocabularyError("teacher review packet applies to NGSL meaning recall")
    items = {i["id"]: i for i in bank["items"]}
    rated = {r["item_id"] for r in session["ratings"]}
    if type(compact) is not bool:
        raise VocabularyError("compact must be Boolean")
    if limit is not None:
        _integer(limit, "limit", 1)
    pending = [{"item_id": r["item_id"], "word": items[r["item_id"]]["word"],
                "reference_definition": items[r["item_id"]]["reference_definition"],
                "answer": r["answer"], "response_sha256": r["response_sha256"]}
               for r in session["responses"] if not r["unknown"] and r["item_id"] not in rated]
    # Compact is bounded even if a caller forgets --limit; omitted rows remain
    # pending. This changes transport only, never sample size or scoring.
    page_limit = 20 if compact and limit is None else limit
    selected = pending if page_limit is None else pending[:page_limit]
    packet = {"audience": "teacher_only_do_not_show_to_learner_during_measurement",
            "rubric": copy.deepcopy(session["rubric"]),
            "pending": selected}
    if compact or limit is not None:
        packet.update(session_binding(session))
        packet.update({"pending_total": len(pending), "included": len(selected),
                       "pending_after_packet": len(pending) - len(selected)})
    if compact:
        # A single complete-session binding replaces repeated response hashes
        # in the model view. Stored ratings still carry their original hashes.
        packet["schema"] = "vocabulary-review-packet-1.0"
        packet["columns"] = ["item_id", "word", "reference_definition", "answer"]
        packet["pending"] = [[row[key] for key in packet["columns"]] for row in selected]
    return packet


class _CellParser(HTMLParser):
    """Read static table cells; never evaluate the upstream JavaScript."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cells, self.current, self.radio, self.in_cell = [], [], None, False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td":
            self.current, self.radio, self.in_cell = [], None, True
        elif tag == "input" and self.in_cell and attrs.get("type") == "radio":
            self.radio = {"name": attrs.get("name"), "value": attrs.get("value")}
            self.current = []

    def handle_data(self, data):
        if self.in_cell:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == "td" and self.in_cell:
            self.cells.append((" ".join("".join(self.current).split()), self.radio))
            self.in_cell = False


def import_vst_html(raw, source_url=VST_URL, *, expected_itemset_sha256=None):
    """Import a full, privately downloaded LexTutor VST14 form and embedded key.

    This is an explicit source import, not redistribution of the research bank.
    The raw page stays outside the public repository. Only static text is read.
    """
    if not isinstance(raw, bytes):
        raise VocabularyError("VST source must be the original HTML bytes")
    source = raw.decode("utf-8", errors="strict")
    parser = _CellParser()
    parser.feed(source)
    keys = {}
    for match in re.finditer(r"(?:if|else if)\s*\(i\s*==\s*(\d+)\)\s*\{var arr=\[([^]]+)\];", source):
        choices = re.findall(r"'([abcd])'", match.group(2))
        if len(choices) == 11:
            keys[int(match.group(1)) + 1] = choices[1:]
    if set(keys) != set(range(1, 15)):
        raise VocabularyError("upstream VST key format changed; no partial test was imported")
    rows, stem, word, stem_number = {}, None, None, None
    for text, radio in parser.cells:
        if radio:
            match = re.fullmatch(r"Lk(\d{2})_Q(\d{1,2})", radio.get("name", ""))
            if not match or radio.get("value") not in list("abcd"):
                continue
            band, number = int(match.group(1)), int(match.group(2))
            if not 1 <= band <= 14 or not 1 <= number <= 10 or not stem or not word or number != stem_number:
                raise VocabularyError("unexpected VST question structure")
            item_id = f"VST14-{band:02d}-{number:02d}"
            item = rows.setdefault(item_id, {"id": item_id, "band": f"{band:02d}k", "word": word,
                                             "stem": stem, "options": {}, "answer": keys[band][number - 1]})
            if radio["value"] in item["options"]:
                raise VocabularyError("duplicate VST choice")
            item["options"][radio["value"]] = text
        else:
            match = re.fullmatch(r"(\d+)\.\s*([A-ZÉÜ-]+):\s*(.+)", text)
            if match:
                stem_number, word, stem = int(match.group(1)), match.group(2), match.group(3)
    source_itemset_sha256 = digest([rows[k] for k in sorted(rows)])
    corrections = []
    coven = rows.get("VST14-12-09", {})
    if coven.get("word") == "COVEN" and coven.get("options", {}).get("c") == "a secret society" and coven.get("answer") == "d":
        coven["answer"] = "c"
        corrections.append({"item_id": "VST14-12-09", "source_answer": "d", "reviewed_answer": "c",
                            "basis": "The author's official answer PDF marks c for COVEN; the imported web key marks d.",
                            "source": VST_AUTHOR_KEY_URL, "reviewed_at": "2026-12-06", "applied_before_testing": True})
    reviewed_items = [rows[k] for k in sorted(rows)]
    itemset_sha256 = digest(reviewed_items)
    expected = expected_itemset_sha256 or VST_REVIEWED_ITEMSET_SHA256
    if itemset_sha256 != expected:
        raise VocabularyError("VST text/options/keys differ from the reviewed complete form; review the new source before starting a test")
    bank = {"schema": "vocabulary-bank-1.0", "bank_id": "vst14-lextutor-import",
            "version": "source-" + hashlib.sha256(raw).hexdigest()[:16] + "-key-review1", "kind": "vst14_mcq",
            "construct": "written receptive word-family recognition, four-choice form",
            "unit": "word_families", "population": 14000,
            "attribution": "Paul Nation and David Beglar (2007), Vocabulary Size Test; digital form by Tom Cobb, Compleat Lexical Tutor. Imported for teacher/learner use; not relicensed as project code.",
            "license": {"id": "source-teacher-use-permission", "redistribution": "No research item bank is bundled in this repository; consult the source terms before redistribution.",
                        "permission_source": VST_AUTHOR_KEY_URL},
            "sources": [{"url": source_url, "sha256": hashlib.sha256(raw).hexdigest(),
                         "retrieved_at": now(), "role": "complete static test and source answer key"}],
            "source_itemset_sha256": source_itemset_sha256,
            "reviewed_itemset_sha256": itemset_sha256, "key_corrections": corrections,
            "bands": [{"id": f"{b:02d}k", "label": f"{b}000 frequency band", "population": 1000} for b in range(1, 15)],
            "items": reviewed_items}
    validate_bank(bank)
    return bank


def import_response_bundle(session, bank, bundle):
    validate_session(session, bank)
    if bundle.get("session_id") != session["session_id"] or bundle.get("bank_sha256") != session["bank_sha256"] or bundle.get("plan_sha256") != session["plan_sha256"]:
        raise VocabularyError("response export belongs to a different session, learner, plan or bank")
    if not isinstance(bundle.get("responses"), list):
        raise VocabularyError("export responses must be a list")
    result = copy.deepcopy(session)
    for position, response in enumerate(bundle["responses"]):
        if position < len(result["responses"]):
            previous = result["responses"][position]
            if any(response.get(k) != previous[k] for k in ("item_id", "answer", "unknown", "assistance")):
                raise VocabularyError("export attempts to rewrite an earlier answer")
            continue
        result = record_response(result, bank, response.get("item_id"), response.get("answer", ""),
                                 unknown=response.get("unknown"), responded_at=response.get("responded_at"),
                                 assistance=response.get("assistance", "none"))
    return result


def render_test(session, bank):
    validate_session(session, bank)
    # Deliberate allowlist: never serialize the bank, definition, answer key or ratings.
    empty = copy.deepcopy(session)
    empty["responses"], empty["ratings"] = [], []
    packet = next_items(empty, bank, len(session["planned_item_ids"]))
    data = {"session_id": session["session_id"], "bank_sha256": session["bank_sha256"],
            "plan_sha256": session["plan_sha256"], "kind": bank["kind"],
            "items": packet["items"], "responses": session["responses"],
            "instructions": packet["instructions"]}
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>词汇测量 · 可暂停续答</title><style>body{max-width:760px;margin:36px auto;padding:0 20px;background:#f4f7fb;color:#162b41;font:18px/1.65 system-ui}main{background:white;border:1px solid #d5e1ee;border-radius:14px;padding:24px}h1{font-size:26px}button,textarea{font:inherit}button{padding:9px 16px;margin:8px 8px 8px 0;border:1px solid #284a78;border-radius:7px;background:#1e4671;color:white}button:disabled{opacity:.5}textarea{display:block;width:96%;min-height:100px}label{display:block;padding:7px}.note{font-size:14px;color:#425c75}#error{color:#aa2632}#stem{font-size:24px;font-weight:650}progress{width:100%}</style>
<h1>词汇测量</h1><p id="instructions"></p><p class="note">正式课程仍先教学再练习；本页是你另行开始的独立测量。答案保存在当前浏览器，并可导出文件交给教师评分。没有网络上传。评分后会给出已测成绩、词汇数量估计及其适用范围；本页不自报 CEFR 等级。</p><main><p id="progressText"></p><progress id="progress"></progress><p id="stem"></p><div id="choices"></div><textarea id="answer" placeholder="写一个常用含义，也可以用中文或举例说明用法"></textarea><label><input id="unknown" type="checkbox"> 我不知道这个词的含义</label><button id="next">保存这一答，继续</button><button id="export">导出作答 / 暂停</button><p id="error" role="status"></p></main><p class="note">每次提交保留首答。若选错输入或遇到材料问题，保留原记录，请教师另做复核，不覆盖历史。尚未作答不记零分；完成词义回答后由教师依据冻结规则审阅。</p>
<script type="application/json" id="payload">''' + payload + '''</script><script>
"use strict";const d=JSON.parse(document.getElementById("payload").textContent),key="english-vocab:"+d.session_id+":"+d.plan_sha256;
let responses=d.responses.slice();const $=x=>document.getElementById(x);let storageAvailable=true;
try{const saved=JSON.parse(localStorage.getItem(key)||"null");if(saved&&Array.isArray(saved.responses)&&saved.responses.length>=responses.length){const aligned=saved.responses.every((r,i)=>d.items[i]&&r.item_id===d.items[i].id);if(aligned)responses=saved.responses;}}catch(e){storageAvailable=false;}
$("instructions").textContent=d.instructions;
function save(){try{localStorage.setItem(key,JSON.stringify({responses}));}catch(e){storageAvailable=false;$("error").textContent="当前环境不能持久保存。请点击导出作答后再关闭页面。";}}
function show(){const i=responses.length,item=d.items[i];$("progressText").textContent=`已作答 ${i} / ${d.items.length}`;$("progress").max=d.items.length;$("progress").value=i;$("choices").replaceChildren();$("answer").value="";$("unknown").checked=false;
if(!item){$("stem").textContent="本次测量已答完。请导出作答交给教师评分和讲解。";$("answer").hidden=true;$("unknown").parentElement.hidden=true;$("next").disabled=true;return;}
$("stem").textContent=item.word+(item.stem?": "+item.stem:"");$("answer").hidden=!!item.options;
if(item.options){for(const [v,text]of Object.entries(item.options)){const label=document.createElement("label"),radio=document.createElement("input");radio.type="radio";radio.name="choice";radio.value=v;label.append(radio,document.createTextNode(" "+v+". "+text));$("choices").append(label);}}}
$("next").onclick=()=>{const item=d.items[responses.length],unknown=$("unknown").checked;let answer=item.options?(document.querySelector('input[name="choice"]:checked')||{}).value:$("answer").value.trim();if(!unknown&&!answer){$("error").textContent="请作答，或明确选择不知道；暂停可直接导出。";return;}responses.push({item_id:item.id,answer:unknown?"":answer,unknown,responded_at:new Date().toISOString(),assistance:"none"});$("error").textContent="";save();show();};
$("export").onclick=()=>{const bundle={schema:"vocabulary-responses-1.0",session_id:d.session_id,bank_sha256:d.bank_sha256,plan_sha256:d.plan_sha256,responses},a=document.createElement("a"),u=URL.createObjectURL(new Blob([JSON.stringify(bundle,null,2)],{type:"application/json"}));a.href=u;a.download="vocabulary-responses-"+d.session_id+".json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);};show();if(!storageAvailable)$("error").textContent="请导出保存；当前环境的浏览器持久存储不可用。";
</script></html>'''


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_new(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # No overwrites: checkpoint names must change, like the main archive workflow.
    with path.open("x", encoding="utf-8") as output:
        output.write(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Real local vocabulary measurement; written receptive counts with named scope, never a global CEFR conversion.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("bank", "start", "next", "respond", "respond-batch", "rate", "rate-batch", "score", "teacher-review", "render", "import-responses"):
        child = sub.add_parser(name)
        child.add_argument("--bank", help="defaults to the bundled licensed NGSL 1.2 bank")
        if name not in {"bank", "start"}:
            child.add_argument("--session", required=True)
        child.add_argument("--out", required=name in {"start", "respond", "respond-batch", "rate", "rate-batch", "render", "import-responses"},
                           help="write a new file and print only its receipt; existing files are never overwritten")
    start = sub.choices["start"]
    start.add_argument("--learner", required=True)
    start.add_argument("--seed", type=int)
    start.add_argument("--per-band", type=int, default=20)
    start.add_argument("--conditions", help="JSON describing actual conditions, not inferred defaults")
    sub.choices["next"].add_argument("--count", type=int, default=5)
    response = sub.choices["respond"]
    response.add_argument("--item", required=True)
    response.add_argument("--answer", default="")
    response.add_argument("--unknown", action="store_true")
    response.add_argument("--assistance", choices=["none", "dictionary", "translation", "hint", "other"], default="none")
    rate = sub.choices["rate"]
    rate.add_argument("--item", required=True)
    rate.add_argument("--correct", choices=["yes", "no"], required=True)
    rate.add_argument("--rater", required=True)
    rate.add_argument("--rationale", required=True)
    rate.add_argument("--alternate-sense-source")
    sub.choices["import-responses"].add_argument("--responses", required=True)
    sub.choices["respond-batch"].add_argument("--responses", required=True, help="bound vocabulary-response-batch-1.0 JSON; new answers only")
    sub.choices["rate-batch"].add_argument("--ratings", required=True, help="bound vocabulary-rating-batch-1.0 JSON with a named rater and per-answer rationales")
    review = sub.choices["teacher-review"]
    review.add_argument("--compact", action="store_true", help="bounded tabular semantic review; 20 pending answers by default")
    review.add_argument("--limit", type=int, help="maximum pending answers to expose; omitted answers stay pending")
    fetch = sub.add_parser("import-vst", help="import private original LexTutor VST14 HTML; do not publish the downloaded research bank")
    fetch.add_argument("--source-html", help="original downloaded HTML; omit to retrieve the known public source")
    fetch.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "import-vst":
            raw = Path(args.source_html).read_bytes() if args.source_html else urllib.request.urlopen(VST_URL, timeout=30).read()
            result = import_vst_html(raw)
            _write_new(args.out, result)
            print(json.dumps({"saved": args.out, **validate_bank(result)}, ensure_ascii=False))
            return 0
        bank = load_bank(args.bank)
        session = _read(args.session) if hasattr(args, "session") else None
        if args.command == "bank":
            result = {**validate_bank(bank), "bank_id": bank["bank_id"], "attribution": bank["attribution"], "construct": bank["construct"], "unit": bank["unit"]}
        elif args.command == "start":
            result = start_session(bank, args.learner, seed=args.seed, sample_per_band=args.per_band,
                                   conditions=_read(args.conditions) if args.conditions else None)
        elif args.command == "next":
            result = next_items(session, bank, args.count)
        elif args.command == "respond":
            result = record_response(session, bank, args.item, args.answer, unknown=args.unknown, assistance=args.assistance)
        elif args.command == "respond-batch":
            result = record_responses(session, bank, _read(args.responses))
        elif args.command == "rate":
            result = rate_response(session, bank, args.item, args.correct == "yes", rater=args.rater,
                                   rationale=args.rationale, alternate_sense_source=args.alternate_sense_source)
        elif args.command == "rate-batch":
            result = rate_responses(session, bank, _read(args.ratings))
        elif args.command == "score":
            result = score_session(session, bank)
        elif args.command == "teacher-review":
            result = teacher_review_packet(session, bank, compact=args.compact, limit=args.limit)
        elif args.command == "import-responses":
            result = import_response_bundle(session, bank, _read(args.responses))
        else:
            result = render_test(session, bank)
        if args.out:
            _write_new(args.out, result)
            receipt = {"saved": args.out}
            if args.command in {"respond-batch", "rate-batch"}:
                receipt.update(session_binding(result))
                receipt.update({"responded": len(result["responses"]), "rated": len(result["ratings"]),
                                "planned": len(result["planned_item_ids"]), "archive_written": False})
            print(json.dumps(receipt, ensure_ascii=False))
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (VocabularyError, OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
