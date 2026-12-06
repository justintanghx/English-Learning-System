#!/usr/bin/env python3
"""Read-only English material frequency audit; never a learner vocabulary test.

The optional wordfreq==3.1.1 package must already be installed in the selected
Python environment. This command never installs packages or calls a service.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib
import importlib.metadata
import json
import math
from pathlib import Path
import sys
import unicodedata


ENGINE_VERSION = "3.1.1"
LIMITATIONS = [
    "Corpus frequency describes reference texts, not this learner's knowledge.",
    "Counts are normalized word forms, not lemmas or word families.",
    "No personal vocabulary-size estimate, known-word coverage, or CEFR level is inferred.",
    "Teacher review candidates require contextual and learner-evidence review before teaching.",
    "The input is declared English; Latin-script languages are not automatically distinguished.",
    "Numbers and punctuation are excluded from word counts; dates and amounts need separate review.",
    "wordfreq data reflects usage through about 2021; specialized terms and phrases need manual review.",
]


class AuditError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def validate_text(text: str) -> str:
    """Reject empty/non-Latin input instead of returning a false English profile."""
    normalized = unicodedata.normalize("NFC", text)
    letters = [char for char in normalized if char.isalpha()]
    if not letters:
        raise AuditError("no_word_tokens", "No alphabetic English word tokens were found.")
    if any("LATIN" not in unicodedata.name(char, "") for char in letters):
        raise AuditError(
            "unsupported_script",
            "Only English material in Latin script is supported. Submit the English passage separately.",
        )
    return normalized


def load_engine():
    """Import the optional engine only after CLI arguments and input are valid."""
    try:
        version = importlib.metadata.version("wordfreq")
    except importlib.metadata.PackageNotFoundError as exc:
        raise AuditError(
            "engine_missing",
            "Optional dependency wordfreq==3.1.1 is not installed in this Python environment. "
            "Install it explicitly in a separate environment if desired; this tool will not install it.",
        ) from exc
    if version != ENGINE_VERSION:
        raise AuditError(
            "engine_version_mismatch",
            f"Expected wordfreq=={ENGINE_VERSION}; found {version}. No frequency results were generated.",
        )
    try:
        module = importlib.import_module("wordfreq")
    except ImportError as exc:
        raise AuditError(
            "engine_unavailable",
            "wordfreq is installed but cannot be imported. Check its optional environment and dependencies.",
        ) from exc
    return version, module.tokenize, module.zipf_frequency


def audit_text(text: str, limit: int = 12) -> dict:
    """Count word forms and rank material terms; do not read or write learner data."""
    if limit < 1:
        raise AuditError("invalid_limit", "The candidate limit must be at least 1.")
    normalized = validate_text(text)
    version, tokenizer, lookup = load_engine()
    try:
        all_tokens = list(tokenizer(normalized, "en"))
        tokens = [token.casefold() for token in all_tokens if any(c.isalpha() for c in token)]
        if not tokens:
            raise AuditError("no_word_tokens", "No alphabetic English word tokens were found.")
        counts = Counter(tokens)
        rows = []
        for token, count in counts.items():
            frequency = float(lookup(token, "en", wordlist="best"))
            if not math.isfinite(frequency) or frequency < 0:
                raise AuditError("invalid_engine_result", "The engine returned an invalid frequency value.")
            rows.append({
                "word_form": token,
                "occurrences": count,
                "zipf_frequency": round(frequency, 2),
                "frequency_status": (
                    "absent_or_below_wordlist_cutoff" if frequency == 0 else "corpus_estimate"
                ),
            })
    except AuditError:
        raise
    except Exception as exc:
        raise AuditError(
            "engine_failed", "The optional engine could not analyze this material. No result was generated.",
        ) from exc
    rows.sort(key=lambda row: (row["zipf_frequency"], -row["occurrences"], row["word_form"]))
    return {
        "schema_version": 1,
        "report_type": "material_lexical_audit",
        "purpose": "teacher_material_preparation",
        "not_a_learner_assessment": True,
        "learner_proficiency_inferred": False,
        "input_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "engine": {
            "name": "wordfreq",
            "version": version,
            "language": "en",
            "wordlist": "best",
            "metric": "Zipf corpus frequency",
            "tokenizer": "wordfreq.tokenize",
            "automatic_language_detection": False,
        },
        "counts": {
            "word_tokens": len(tokens),
            "distinct_word_forms": len(counts),
            "excluded_nonword_tokens": len(all_tokens) - len(tokens),
        },
        "ranking_rule": "lower_corpus_frequency_then_higher_occurrence_count_then_word_form",
        "word_forms_by_frequency": rows,
        "teacher_review_candidates": rows[:limit],
        "candidate_limit": limit,
        "limitations": LIMITATIONS.copy(),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Read-only English material audit using optional wordfreq==3.1.1. "
            "Outputs JSON to stdout. This is NOT a personal vocabulary-size or CEFR test."
        )
    )
    parser.add_argument("--input", required=True, help="UTF-8 text file, or - for stdin; never modified")
    parser.add_argument("--limit", type=int, default=12, help="Maximum teacher review candidates (default: 12)")
    args = parser.parse_args(argv)
    try:
        if args.limit < 1:
            raise AuditError("invalid_limit", "The candidate limit must be at least 1.")
        if args.input == "-":
            text = sys.stdin.read()
        else:
            text = Path(args.input).read_text(encoding="utf-8")
        result = audit_text(text, args.limit)
    except (OSError, UnicodeError) as exc:
        error = {"error": "input_unreadable", "message": "Input must be a readable UTF-8 text file."}
        print(json.dumps(error, ensure_ascii=False), file=sys.stderr)
        return 2
    except AuditError as exc:
        print(json.dumps({"error": exc.code, "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
