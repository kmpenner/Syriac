#!/usr/bin/env python3
"""Run the Classical Syriac Diagnostic LLM Benchmark and generate a diagnostic report.

Supports:
  --provider openrouter   OpenRouter API (requires OPENROUTER_API_KEY env var)
  --provider llm          Simon Willison's `llm` CLI (`llm -m <model>`)
  --dry-run               Deterministic mock run to verify the pipeline (no API calls)

Examples:
  python3 benchmark/run_benchmark.py --dry-run
  python3 benchmark/run_benchmark.py --provider openrouter --model google/gemini-2.5-pro
  python3 benchmark/run_benchmark.py --provider llm --model claude-3.7-sonnet --suite mc
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH_PATH = os.path.join(HERE, "syriac_bench.jsonl")
RESULTS_DIR = os.path.join(HERE, "results")

SYSTEM_PROMPT = (
    "You are an expert in Classical Syriac (Estrangela/Serto script, Peal/Paael/Aphel "
    "and passive stems, classical grammar). Answer concisely and accurately."
)

# Syriac combining diacritics (points, vowels, syame, etc.) for consonantal normalization
SYRIAC_DIACRITICS_RE = re.compile(r"[\u0730-\u074A\u0308\u0307\u0323\u0711]")


def load_items(suite: str, limit: int = 0):
    items = []
    with open(BENCH_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            it = json.loads(line)
            if suite != "all" and it["format"] != suite:
                continue
            items.append(it)
    if limit > 0:
        items = items[:limit]
    return items


def format_prompt(it: dict) -> str:
    if it["format"] == "mc":
        c = it["choices"]
        return (
            f"{it['prompt']}\n\n"
            f"A. {c['A']}\n"
            f"B. {c['B']}\n"
            f"C. {c['C']}\n"
            f"D. {c['D']}\n\n"
            "Respond with ONLY the single letter (A, B, C, or D) of the best answer."
        )
    return it["prompt"]


def call_openrouter(model: str, prompt: str, temperature: float = 0.0) -> str:
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        sys.exit("Error: OPENROUTER_API_KEY environment variable is not set.")
    payload = json.dumps({
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://kmpenner.github.io/Syriac/",
            "X-Title": "Syriac Diagnostic Benchmark",
        },
        method="POST",
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["choices"][0]["message"]["content"].strip()
        except (urllib.error.URLError, TimeoutError, KeyError) as e:
            if attempt == 2:
                return f"[API_ERROR: {e}]"
            time.sleep(2 ** attempt)
    return "[API_ERROR]"


def call_llm_cli(model: str, prompt: str) -> str:
    cmd = ["llm", "-m", model, "-s", SYSTEM_PROMPT]
    res = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        return f"[LLM_CLI_ERROR: {res.stderr.strip()}]"
    return res.stdout.strip()


def call_mock(it: dict, rng: random.Random) -> str:
    """Deterministic mock model with realistic strengths/weaknesses for pipeline testing."""
    if it["format"] == "mc":
        # Simulate stronger performance on M1, weaker on classical traps & verbal suffixes
        p_correct = {
            "script_orthography": 0.90,
            "vocabulary_lexicon": 0.85,
            "noun_morphology": 0.80,
            "verbal_morphology_peal": 0.78,
            "derived_stems": 0.65,
            "weak_verbs": 0.60,
            "verbal_suffixes": 0.50,
            "syntax_translation": 0.75,
            "classical_trap_diagnostics": 0.35,
        }.get(it["skill"], 0.70)
        if rng.random() < p_correct:
            return it["answer"]
        wrong = [k for k in "ABCD" if k != it["answer"]]
        return rng.choice(wrong)
    if it["format"] == "production":
        if it["direction"] == "syriac_to_english":
            return it["reference"].split(",")[0].strip() if rng.random() < 0.7 else "unknown"
        return it["reference"] if rng.random() < 0.5 else "ܟܬܒ"
    # Translation
    return "\n".join(f"{s['index']}. {s['reference_english']}" for s in it["sentences"])


def extract_mc_letter(response: str) -> str:
    r = response.strip()
    m = re.match(r"^\(?([A-D])\)?[\.\:\s]*$", r, re.I)
    if m:
        return m.group(1).upper()
    m = re.search(r"\b(?:answer|option|choice)\s*(?:is|:)?\s*\(?([A-D])\)?\b", r, re.I)
    if m:
        return m.group(1).upper()
    m = re.match(r"^\(?([A-D])\)?[\.\:\)]", r, re.I)
    if m:
        return m.group(1).upper()
    return "?"


def norm_english(s: str) -> set:
    s = s.lower()
    s = re.sub(r"\([^)]*\)", "", s)
    parts = re.split(r"[,;/]", s)
    out = set()
    for p in parts:
        p = re.sub(r"[^a-z\s-]", "", p).strip()
        p = re.sub(r"^(to|a|an|the)\s+", "", p).strip()
        if p:
            out.add(p)
    return out


def norm_syriac(s: str) -> str:
    s = SYRIAC_DIACRITICS_RE.sub("", s)
    # Keep only Syriac letters (U+0710..U+072F)
    return "".join(ch for ch in s if "\u0710" <= ch <= "\u072f")


def grade_item(it: dict, response: str) -> dict:
    fmt = it["format"]
    if fmt == "mc":
        pred = extract_mc_letter(response)
        correct = pred == it["answer"]
        return {"score": 1.0 if correct else 0.0, "correct": correct, "predicted": pred}
    if fmt == "production":
        syns = it.get("synonyms") or []
        if it["direction"] == "syriac_to_english":
            ref_set = norm_english(it["reference"])
            for s in syns:
                ref_set |= norm_english(s)
            pred_set = norm_english(response)
            correct = bool(ref_set & pred_set) or any(
                r in p or p in r for r in ref_set for p in pred_set if len(p) >= 3
            )
            return {"score": 1.0 if correct else 0.0, "correct": correct, "predicted": response.strip()}
        else:
            ref_syr_set = {norm_syriac(it["reference"])} | {norm_syriac(s) for s in syns}
            ref_syr_set.discard("")
            pred_syr = norm_syriac(response)
            correct = bool(pred_syr) and (pred_syr in ref_syr_set)
            return {"score": 1.0 if correct else 0.0, "correct": correct, "predicted": pred_syr or response.strip()}
    # Translation: ungraded unless an LLM judge is added later
    return {"score": None, "correct": None, "predicted": response.strip()}


def write_diagnostic_report(run_dir: str, model_label: str, records: list):
    graded = [r for r in records if r["score"] is not None]
    mc_recs = [r for r in graded if r["format"] == "mc"]
    prod_recs = [r for r in graded if r["format"] == "production"]
    trap_recs = [r for r in mc_recs if r["skill"] == "classical_trap_diagnostics"]
    trans_recs = [r for r in records if r["format"] == "translation"]

    def pct(recs):
        if not recs:
            return "N/A"
        s = sum(r["score"] for r in recs)
        return f"{s:.0f}/{len(recs)} ({100.0 * s / len(recs):.1f}%)"

    lines = [
        f"# Syriac Diagnostic Benchmark Report: `{model_label}`",
        "",
        f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 1. Executive Scoreboard",
        "",
        "| Suite | Score |",
        "| :--- | :--- |",
        f"| **Overall Auto-Graded** | {pct(graded)} |",
        f"| Multiple Choice (Course + Traps) | {pct(mc_recs)} |",
        f"| Classical Syriac Trap Diagnostics | {pct(trap_recs)} |",
        f"| Open-Ended Production (Lexicon & Script) | {pct(prod_recs)} |",
        f"| Unseen Translation Passages | {len(trans_recs)} passage(s) logged below for rubric review |",
        "",
        "## 2. Diagnostic Profile by Skill Dimension (Weakest First)",
        "",
        "| Skill Dimension | Score | Status |",
        "| :--- | :--- | :--- |",
    ]

    by_skill = defaultdict(list)
    for r in graded:
        by_skill[r["skill"]].append(r)

    skill_rows = []
    for sk, recs in by_skill.items():
        acc = sum(r["score"] for r in recs) / len(recs)
        skill_rows.append((acc, sk, recs))
    for acc, sk, recs in sorted(skill_rows):
        status = "STRONG" if acc >= 0.85 else ("MODERATE" if acc >= 0.65 else "WEAK")
        lines.append(f"| `{sk}` | {pct(recs)} | {status} |")

    lines += [
        "",
        "## 3. Accuracy by Course Module",
        "",
        "| Module | Coverage | Score |",
        "| :--- | :--- | :--- |",
    ]
    mod_names = {
        1: "Lessons 0-4 (Script, Nouns, Peal Present/Past, Suffixes)",
        2: "Lessons 5-8 (Aphel, Paael, Weak Roots, Imperfect)",
        3: "Lessons 9-12 (Imperatives, Passives, Verbal Suffixes, Syntax)",
    }
    for m in (1, 2, 3):
        mrecs = [r for r in graded if r["module"] == m]
        lines.append(f"| Module {m} | {mod_names[m]} | {pct(mrecs)} |")

    lines += [
        "",
        "## 4. Accuracy by Lesson (0-12)",
        "",
        "| Lesson | Score |",
        "| :--- | :--- |",
    ]
    for les in range(13):
        lrecs = [r for r in graded if r["lesson"] == les]
        lines.append(f"| Lesson {les:02d} | {pct(lrecs)} |")

    if trap_recs:
        lines += [
            "",
            "## 5. Classical Syriac Trap Diagnostics",
            "",
            "| ID | Result | Prompt (abbreviated) | Model | Key |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
        for r in trap_recs:
            res = "PASS" if r["correct"] else "FAIL"
            short_p = r["prompt"][:75] + ("..." if len(r["prompt"]) > 75 else "")
            lines.append(f"| `{r['id']}` | {res} | {short_p} | {r['predicted']} | {r['answer']} |")

    # Show up to 10 missed items from the weakest skills
    missed = [r for r in graded if not r["correct"]]
    if missed:
        lines += ["", "## 6. Sample Missed Items (Error Analysis)", ""]
        for r in missed[:10]:
            expected = r.get("answer_text") or r.get("reference")
            lines.append(f"- **`{r['id']}`** (`{r['skill']}`, L{r['lesson']:02d}): {r['prompt']}")
            lines.append(f"  - Predicted: `{r['predicted']}` | Expected: `{expected}`")

    if trans_recs:
        lines += ["", "## 7. Unseen Translation Passages (For Rubric / Judge Review)", ""]
        for r in trans_recs:
            lines.append(f"### {r['label']} (`{r['id']}`)")
            lines.append("")
            lines.append("**Model Output:**")
            lines.append("```")
            lines.append(r["response"])
            lines.append("```")
            lines.append("")
            lines.append("**Reference Key:**")
            for s in r["sentences"]:
                lines.append(f"{s['index']}. {s['syriac']} (*{s['transliteration']}*) — {s['reference_english']}")
            lines.append("")

    report_path = os.path.join(run_dir, "report.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return report_path


def main():
    ap = argparse.ArgumentParser(description="Run Classical Syriac Diagnostic Benchmark")
    ap.add_argument("--provider", choices=["openrouter", "llm"], default="openrouter")
    ap.add_argument("--model", default="mock-model", help="Model identifier")
    ap.add_argument("--suite", choices=["all", "mc", "production", "translation"], default="all")
    ap.add_argument("--limit", type=int, default=0, help="Optional cap on number of items")
    ap.add_argument("--workers", type=int, default=8, help="Concurrent API workers (default 8)")
    ap.add_argument("--dry-run", action="store_true", help="Run with deterministic mock responses")
    args = ap.parse_args()

    if not os.path.exists(BENCH_PATH):
        sys.exit(f"Benchmark dataset not found at {BENCH_PATH}. Run build_benchmark.py first.")

    items = load_items(args.suite, args.limit)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_model = re.sub(r"[^a-zA-Z0-9._-]+", "_", "dry_run" if args.dry_run else args.model)
    run_dir = os.path.join(RESULTS_DIR, f"{ts}_{safe_model}")
    os.makedirs(run_dir, exist_ok=True)

    rng = random.Random(42)
    resp_path = os.path.join(run_dir, "responses.jsonl")

    def eval_one(idx_it):
        idx, it = idx_it
        prompt = format_prompt(it)
        if args.dry_run:
            response = call_mock(it, random.Random(42 + idx))
        elif args.provider == "openrouter":
            response = call_openrouter(args.model, prompt)
        else:
            response = call_llm_cli(args.model, prompt)
        grade = grade_item(it, response)
        return idx, {**it, "response": response, **grade}

    records = [None] * len(items)
    if args.dry_run or args.workers <= 1:
        for idx, it in enumerate(items):
            _, rec = eval_one((idx, it))
            records[idx] = rec
            if not args.dry_run and (idx + 1) % 25 == 0:
                print(f"  [{idx + 1}/{len(items)}] completed...", flush=True)
    else:
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
            for idx, rec in ex.map(eval_one, enumerate(items)):
                records[idx] = rec
                done += 1
                if done % 25 == 0 or done == len(items):
                    print(f"  [{done}/{len(items)}] completed...", flush=True)

    with open(resp_path, "w", encoding="utf-8") as rf:
        for rec in records:
            rf.write(json.dumps(rec, ensure_ascii=False) + "\n")

    model_label = "dry_run (mock)" if args.dry_run else f"{args.provider}:{args.model}"
    report_path = write_diagnostic_report(run_dir, model_label, records)
    print(f"Run complete: {len(records)} items")
    print(f"  Responses: {resp_path}")
    print(f"  Diagnostic report: {report_path}")


if __name__ == "__main__":
    main()
