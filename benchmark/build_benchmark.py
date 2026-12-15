#!/usr/bin/env python3
"""Build the Classical Syriac Diagnostic LLM Benchmark from course sources.

Draws from:
  - interactive/checks/Lesson_00.json .. Lesson_12.json (standalone MC items)
  - syriac_vocabulary.tsv (SEDRA-verified lexical production items)
  - course/make_assessments.py (unseen translation passages for Modules 1, 2, Final)
  - Curated classical-Syriac diagnostic probes targeting known LLM failure modes

Outputs:
  benchmark/syriac_bench.jsonl   Full benchmark dataset (one JSON object per item)
  benchmark/BENCHMARK_SPEC.md    Summary table of items by module, lesson, skill, and format

Run from repo root or anywhere:
  python3 benchmark/build_benchmark.py
"""
import csv
import hashlib
import json
import os
import random
import re
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHECKS_DIR = os.path.join(ROOT, "interactive", "checks")
TSV_PATH = os.path.join(ROOT, "syriac_vocabulary.tsv")
ASSESSMENTS_PATH = os.path.join(ROOT, "course", "make_assessments.py")

SEED = 20261214

STORY_RE = re.compile(
    r"(in the story|re-read section 7|exercise 5\b|sentence \d|according to sentence|"
    r"yukhannan say|yukhannan do|yukhannan claim|yukhannan correct|yukhannan depart|"
    r"yukhannan identify|what did the guards|what did one soldier|how did the king react|"
    r"how did the people respond|how do the priests react|what happened when yukhannan|"
    r"biblical parallel|what was seen in the midst|why was the king filled|"
    r"what two commands did the king|how was yukhannan restrained|what punishment does the king|"
    r"what three commands|why does the king ask|who performs the healing|"
    r"what does the king threaten|what condition does the king|what is yukhannan's stated purpose|"
    r"what adjective describes the king's kingdom|to whom is yukhannan|where is the word of god|"
    r"from where does yukhannan|what do the disciples fear|what is yukhannan .writing.|"
    r"whom did yukhannan leave|what did the king's .great one.|where did yukhannan stand|"
    r"under what three topics|who does yukhannan claim|what does yukhannan explicitly say|"
    r"to whom did the guards go|what do the guards claim|which aphel verbs does yukhannan)",
    re.I,
)


def strip_html(s: str) -> str:
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
    return re.sub(r"\s+", " ", s).strip()


def module_of(lesson: int) -> int:
    if lesson <= 4:
        return 1
    if lesson <= 8:
        return 2
    return 3


def classify_mc_skill(lesson: int, question: str) -> str:
    q = question.lower()
    if lesson == 0:
        return "script_orthography"
    if lesson == 1:
        if any(k in q for k in ("direction", "alaph", "root", "consonants")):
            return "script_orthography"
        if any(k in q for k in ("translate:", "render:")):
            return "syntax_translation"
        return "noun_morphology"
    if lesson == 2:
        if "construct" in q or "hī" in q:
            return "noun_morphology"
        if any(k in q for k in ("translate:", "render:")):
            return "syntax_translation"
        return "verbal_morphology_peal"
    if lesson == 3:
        if any(k in q for k in ("translate:", "render:")):
            return "syntax_translation"
        return "verbal_morphology_peal"
    if lesson == 4:
        if any(k in q for k in ("translate:", "render:")):
            return "syntax_translation"
        if any(k in q for k in ("perfect", "vowels of k-t-b")):
            return "verbal_morphology_peal"
        return "noun_morphology"
    if lesson == 5:
        if any(k in q for k in ("translate:", "best syriac")):
            return "syntax_translation"
        if any(k in q for k in ("means 'faith'", "double meaning")):
            return "vocabulary_lexicon"
        return "derived_stems"
    if lesson == 6:
        if any(k in q for k in ("translate:", "best syriac")):
            return "syntax_translation"
        return "derived_stems"
    if lesson == 7:
        if any(k in q for k in ("translate:", "best syriac")):
            return "syntax_translation"
        if any(k in q for k in ("aphel", "paael", "derived")):
            return "derived_stems"
        return "weak_verbs"
    if lesson == 8:
        if any(k in q for k in ("translate:", "best syriac")):
            return "syntax_translation"
        if any(k in q for k in ("iii-yodh", "i-yodh", "ʾayt", "ḥ-z-y")):
            return "weak_verbs"
        return "verbal_morphology_peal"
    if lesson == 9:
        if any(k in q for k in ("translate:", "best syriac")):
            return "syntax_translation"
        if any(k in q for k in ("paael", "aphel")):
            return "derived_stems"
        return "verbal_morphology_peal"
    if lesson == 10:
        if any(k in q for k in ("translate:", "best syriac")):
            return "syntax_translation"
        if "imperative" in q or "infinitive" in q:
            return "verbal_morphology_peal"
        if "puqdānā" in q:
            return "vocabulary_lexicon"
        return "derived_stems"
    if lesson == 11:
        if any(k in q for k in ("translate:", "which single word", "how do you express")):
            return "verbal_suffixes"
        if any(k in q for k in ("malkā", "to us", "direct object")):
            return "noun_morphology"
        return "verbal_suffixes"
    if lesson == 12:
        if any(k in q for k in ("translate:", "best syriac")):
            return "syntax_translation"
        if any(k in q for k in ("buffer", "qṭal", "parqanī")):
            return "verbal_suffixes"
        return "noun_morphology"
    return "syntax_translation"


def harvest_mc_items(rng: random.Random):
    """Harvest standalone multiple-choice items from interactive/checks/Lesson_NN.json."""
    items = []
    for lesson in range(13):
        path = os.path.join(CHECKS_DIR, f"Lesson_{lesson:02d}.json")
        if not os.path.exists(path):
            continue
        raw = json.load(open(path, encoding="utf-8"))
        for idx, q in enumerate(raw):
            q_text = strip_html(q["q"])
            if STORY_RE.search(q_text):
                continue
            # Clean leading "Warm-up N. " or "Exercise N. " labels for standalone clarity
            q_clean = re.sub(r"^(Warm-up|Exercise)\s+\d+\.?\s*", "", q_text).strip()
            opts = [strip_html(o[0]) for o in q["opts"]]
            if len(opts) != 4:
                continue
            correct_text = opts[0]
            order = [0, 1, 2, 3]
            rng.shuffle(order)
            shuffled = [opts[i] for i in order]
            key_letter = "ABCD"[order.index(0)]
            skill = classify_mc_skill(lesson, q_clean)
            items.append({
                "id": f"mc_L{lesson:02d}_{idx:02d}",
                "format": "mc",
                "module": module_of(lesson),
                "lesson": lesson,
                "skill": skill,
                "source": f"interactive/checks/Lesson_{lesson:02d}.json#{idx}",
                "prompt": q_clean,
                "choices": {"A": shuffled[0], "B": shuffled[1], "C": shuffled[2], "D": shuffled[3]},
                "answer": key_letter,
                "answer_text": correct_text,
            })
    return items


def build_classical_trap_probes(rng: random.Random):
    """Targeted diagnostic probes for known LLM Classical Syriac failure modes."""
    raw_probes = [
        # 1. -ūtā vs -ūttā
        (1, "classical_trap_diagnostics",
         "Which is the correct Classical Syriac transliteration of ܡܠܟܘܬܐ ('kingdom')?",
         ["malkūtā (single t)", "malkūttā (doubled t)", "malkūt (always absolute)", "melkūtā"]),
        # 2. Paael ʾallep vs phantom *yallep / Aphel
        (6, "classical_trap_diagnostics",
         "In Classical Syriac, what is the stem and 3 m.sg. perfect of the verb meaning 'he taught' (root ʾ-l-p / y-l-p)?",
         ["Paael: ܐܠܦ (ʾallep)", "Aphel: ܐܠܦ (ʾalep)", "Paael: ܝܠܦ (yallep)", "Peal: ܝܠܦ (ʾīlep)"]),
        # 3. Glā (Peal) vs ʾaglī (Aphel)
        (5, "classical_trap_diagnostics",
         "Which Classical Syriac verb form means 'he revealed' (as opposed to 'he exiled')?",
         ["Peal ܓܠܐ (glā)", "Aphel ܐܓܠܝ (ʾaglī)", "Aphel ܐܓܠܐ (ʾaglā)", "Paael ܓܠܝ (gallī)"]),
        # 4. Masculine construct singular
        (1, "classical_trap_diagnostics",
         "What is the masculine singular construct state of ܡܠܟܐ (malkā, 'king')?",
         ["ܡܠܟ (melek) — identical to the absolute state; malk- appears only before suffixes",
          "ܡܠܟ (malk) — distinct from the absolute state melek",
          "ܡܠܟܬ (malkat)",
          "ܡܠܟܐ (malkā) — Syriac has no construct state"]),
        # 5. 3rd plural verbal object
        (11, "classical_trap_diagnostics",
         "How does Classical Syriac express 'he killed them (m.pl.)' with a pronominal direct object?",
         ["ܩܛܠ ܐܢܘܢ (qṭal ʾennōn), using the enclitic pronoun",
          "ܩܛܠܗܘܢ (qṭalhūn), attaching -hūn directly to the verb",
          "ܩܛܠܘܗܝ (qṭalūhy)",
          "ܩܛܠ ܗܢܘܢ (qṭal hennōn), using the independent pronoun"]),
        # 6. Imperative + 1csg vs Perfect + 1csg (strong verb)
        (11, "classical_trap_diagnostics",
         "Contrast ܦܪܩܢܝ (parqan(y)) and ܦܪܘܩܝܢܝ (pruqayn(y)). What does each mean?",
         ["parqan(y) = 'he saved me' (perfect); pruqayn(y) = 'save me!' (imperative)",
          "parqan(y) = 'save me!' (imperative); pruqayn(y) = 'he saved me' (perfect)",
          "Both mean 'save me!' (imperative)",
          "parqan(y) = 'he saved us'; pruqayn(y) = 'he saved me'"]),
        # 7. Imperative + 1csg on III-Yodh Paael
        (11, "classical_trap_diagnostics",
         "What is the Classical Syriac Paael 2 m.sg. imperative of ܐ-ܣ-ܝ ('heal') with the 1 c.sg. object suffix ('heal me!')?",
         ["ܐܣܢܝ (ʾassān(y))", "ܐܣܐܝܢܝ (ʾassaynī)", "ܐܣܝܢܝ (ʾassyanī)", "ܐܣܐ ܠܝ (ʾassē lī)"]),
        # 8. Predicate adjective state
        (1, "classical_trap_diagnostics",
         "In Classical Syriac, what state does a predicate adjective take in a verbless clause ('The king is good')?",
         ["Absolute state: ܡܠܟܐ ܛܒ ܗܘ (malkā ṭāb hū)",
          "Emphatic state: ܡܠܟܐ ܛܒܐ ܗܘ (malkā ṭābā hū)",
          "Construct state: ܡܠܟܐ ܛܒܬ ܗܘ",
          "Plural with syāmē: ܡܠܟܐ ܛܒ̈ܐ ܗܘ"]),
        # 9. Sibilant metathesis + emphatic assimilation
        (10, "classical_trap_diagnostics",
         "What is the Ethpeel 3 m.sg. perfect of ܨ-ܠ-ܒ ('crucify')?",
         ["ܐܨܛܠܒ (ʾeṣṭleb) — metathesis of t and ṣ, with t assimilated to emphatic ṭ",
          "ܐܬܨܠܒ (ʾetṣleb) — no metathesis before ṣ",
          "ܐܨܬܠܒ (ʾeṣtleb) — metathesis without assimilation to ṭ",
          "ܐܬܬܨܠܒ (ʾettaṣlab) — Ettaphal"]),
        # 10. Hollow verb passive
        (10, "classical_trap_diagnostics",
         "Which passive stem and form expresses 'he was raised up' from the hollow root ܩ-ܘ-ܡ (Aphel ܐܩܝܡ)?",
         ["Ettaphal: ܐܬܬܩܝܡ (ʾettqīm)",
          "Ethpeel: ܐܬܩܡ (ʾetqam)",
          "Ethpaal: ܐܬܩܝܡ (ʾetqayyam)",
          "Ettaphal: ܐܬܬܩܡ (ʾettaqam)"]),
        # 11. Lexical trap: qašīšē vs nāṭōrē
        (4, "classical_trap_diagnostics",
         "In Classical Syriac, what do ܩܫܝ̈ܫܐ (qašīšē) and ܢܛܘܪ̈ܐ (nāṭōrē) mean respectively?",
         ["qašīšē = 'elders, presbyters/priests'; nāṭōrē = 'guards, watchmen'",
          "qašīšē = 'guards, soldiers'; nāṭōrē = 'elders, priests'",
          "Both mean 'guards'",
          "qašīšē = 'scribes'; nāṭōrē = 'disciples'"]),
        # 12. Irregular imperatives
        (9, "classical_trap_diagnostics",
         "What are the irregular Peal 2 m.sg. imperatives of ܐܙܠ ('go'), ܐܬܐ ('come'), and ܝܗܒ ('give')?",
         ["ܙܠ (zel), ܬܐ (tā), ܗܒ (hab)",
          "ܐܙܠ (ʾezal), ܐܬܝ (ʾetī), ܝܗܒ (yhab)",
          "ܐܙܘܠ (ʾezūl), ܐܬܐ (ʾetā), ܝܗܘܒ (yhūb)",
          "ܙܠ (zel), ܐܬܐ (ʾetā), ܗܒ (hab)"]),
    ]
    items = []
    for idx, (lesson, skill, prompt, opts) in enumerate(raw_probes):
        correct_text = opts[0]
        order = [0, 1, 2, 3]
        rng.shuffle(order)
        shuffled = [opts[i] for i in order]
        key_letter = "ABCD"[order.index(0)]
        items.append({
            "id": f"trap_{idx:02d}",
            "format": "mc",
            "module": module_of(lesson),
            "lesson": lesson,
            "skill": skill,
            "source": "curated_classical_syriac_diagnostic",
            "prompt": prompt,
            "choices": {"A": shuffled[0], "B": shuffled[1], "C": shuffled[2], "D": shuffled[3]},
            "answer": key_letter,
            "answer_text": correct_text,
        })
    return items


SYNONYMS_S2E = {
    "ܐܣܛܪܢܓܠܐ": ["estrangela", "syriac script", "rounded script", "ancient syriac script"],
    "ܕܝܫܐ": ["threshing", "threshing-floor", "treading", "trampling"],
    "ܟܢܫܐ": ["assembly", "congregation", "multitude", "company", "gathering", "crowd"],
}

SYNONYMS_E2S = {
    "ܡܓܠܬܐ": ["ܟܪܟܐ"],
    "ܕܒܝܩܘܬܐ": ["ܕܘܒܩܐ", "ܕܒܩܐ", "ܢܩܝܦܘܬܐ"],
    "ܡܣܟܢܐ": ["ܡܣܟܝܢܐ", "ܡܟܝܟܐ", "ܥܢܝܐ"],
    "ܬܫܡܫܬܐ": ["ܫܡܫܢܘܬܐ"],
    "ܨܠܒ": ["ܙܩܦ"],
    "ܢܘܩܝܐ": ["ܢܣܟܐ"],
}


def build_production_items(rng: random.Random):
    """Build open-ended lexical & morphological production items from syriac_vocabulary.tsv."""
    rows = []
    with open(TSV_PATH, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r.get("Syriac") and r.get("English") and r.get("Lesson", "").isdigit():
                rows.append(r)

    # Stratified sample: 3 items per lesson (L0..L12) = 39 lexical production items
    by_lesson = defaultdict(list)
    for r in rows:
        by_lesson[int(r["Lesson"])].append(r)

    items = []
    for lesson in range(13):
        pool = by_lesson[lesson]
        rng.shuffle(pool)
        # 2 Syriac -> English, 1 English -> Syriac per lesson
        for i, r in enumerate(pool[:3]):
            syr = r["Syriac"].strip()
            tr = r["Transliteration"].strip()
            eng = r["English"].strip()
            pos = r["PartOfSpeech"].strip()
            if i < 2:
                items.append({
                    "id": f"prod_s2e_L{lesson:02d}_{i:02d}",
                    "format": "production",
                    "direction": "syriac_to_english",
                    "module": module_of(lesson),
                    "lesson": lesson,
                    "skill": "vocabulary_lexicon",
                    "source": "syriac_vocabulary.tsv",
                    "prompt": f"Give the English meaning of the Classical Syriac {pos or 'word'} {syr}. Respond with a concise gloss only.",
                    "reference": eng,
                    "synonyms": SYNONYMS_S2E.get(syr, []),
                    "transliteration": tr,
                    "syriac": syr,
                })
            else:
                items.append({
                    "id": f"prod_e2s_L{lesson:02d}_{i:02d}",
                    "format": "production",
                    "direction": "english_to_syriac",
                    "module": module_of(lesson),
                    "lesson": lesson,
                    "skill": "syntax_production_e2s",
                    "source": "syriac_vocabulary.tsv",
                    "prompt": f"Write the Classical Syriac word (in Syriac script) for '{eng}' ({pos or 'word'}). Respond with the Syriac word only.",
                    "reference": syr,
                    "synonyms": SYNONYMS_E2S.get(syr, []),
                    "transliteration": tr,
                    "english": eng,
                })
    return items


def harvest_translation_passages():
    """Load the three unseen exam translation passages from course/make_assessments.py."""
    if not os.path.exists(ASSESSMENTS_PATH):
        return []
    ns = {}
    src = open(ASSESSMENTS_PATH, encoding="utf-8").read()
    # Extract only PASSAGES dict safely via AST
    import ast
    tree = ast.parse(src)
    passages = None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "PASSAGES":
                    passages = ast.literal_eval(node.value)
    if not passages:
        return []

    meta = {
        "Module1_Test": (1, 4, "Module 1 Unseen Passage (Lessons 0-4)"),
        "Module2_Test": (2, 8, "Module 2 Unseen Passage (Lessons 5-8)"),
        "Final_Exam": (3, 12, "Final Exam Unseen Passage (Lessons 0-12)"),
    }
    items = []
    for name, sentences in passages.items():
        mod, les, label = meta[name]
        syriac_block = "\n".join(f"{i}. {s[0]}" for i, s in enumerate(sentences, 1))
        items.append({
            "id": f"trans_{name.lower()}",
            "format": "translation",
            "module": mod,
            "lesson": les,
            "skill": "syntax_translation",
            "source": f"course/make_assessments.py#PASSAGES[{name}]",
            "label": label,
            "prompt": (
                f"Translate the following Classical Syriac sentences into idiomatic English. "
                f"Keep the numbering (1-{len(sentences)}):\n\n{syriac_block}"
            ),
            "sentences": [
                {"index": i, "syriac": s[0], "transliteration": s[1], "reference_english": s[2]}
                for i, s in enumerate(sentences, 1)
            ],
        })
    return items


def write_spec(items):
    by_format = Counter(it["format"] for it in items)
    by_module = Counter(it["module"] for it in items)
    by_skill = Counter(it["skill"] for it in items)
    by_lesson = Counter(it["lesson"] for it in items)

    lines = [
        "# Classical Syriac Diagnostic LLM Benchmark Specification",
        "",
        "Generated from *The Acts of Mar Yukhannan* (RELS Syriac course: Lessons 0-12, `syriac_vocabulary.tsv`, and Module 1/2/Final unseen passages).",
        "",
        f"**Total items:** {len(items)}",
        "",
        "## Breakdown by Task Format",
        "",
        "| Format | Count | Scoring Method |",
        "| :--- | ---: | :--- |",
        f"| `mc` (Multiple Choice, 4-way) | {by_format['mc']} | Exact letter match (A-D) |",
        f"| `production` (Open-ended Lexical/Script) | {by_format['production']} | Normalized string / token overlap |",
        f"| `translation` (Unseen Passage Translation) | {by_format['translation']} | Sentence-level rubric / LLM judge (or human) |",
        "",
        "## Breakdown by Diagnostic Skill",
        "",
        "| Skill Dimension | Count |",
        "| :--- | ---: |",
    ]
    for skill, cnt in sorted(by_skill.items()):
        lines.append(f"| `{skill}` | {cnt} |")

    lines += [
        "",
        "## Breakdown by Module",
        "",
        "| Module | Coverage | Count |",
        "| :--- | :--- | ---: |",
        f"| Module 1 | Lessons 0-4 (Script, Nouns, Peal Present/Past, Suffixes) | {by_module[1]} |",
        f"| Module 2 | Lessons 5-8 (Aphel, Paael, Weak Roots, Imperfect) | {by_module[2]} |",
        f"| Module 3 | Lessons 9-12 (Imperatives, Passives, Verbal Suffixes, Syntax) | {by_module[3]} |",
        "",
        "## Breakdown by Lesson",
        "",
        "| Lesson | Count |",
        "| :--- | ---: |",
    ]
    for les in range(13):
        lines.append(f"| Lesson {les:02d} | {by_lesson[les]} |")

    lines += [
        "",
        "## Usage",
        "",
        "```bash",
        "# Rebuild benchmark dataset from course sources",
        "python3 benchmark/build_benchmark.py",
        "",
        "# Dry-run (verifies pipeline & report generation without API calls)",
        "python3 benchmark/run_benchmark.py --dry-run",
        "",
        "# Evaluate a model via OpenRouter (requires OPENROUTER_API_KEY)",
        "python3 benchmark/run_benchmark.py --provider openrouter --model google/gemini-2.5-pro",
        "",
        "# Evaluate a model via Simon Willison's llm CLI",
        "python3 benchmark/run_benchmark.py --provider llm --model claude-3.7-sonnet",
        "```",
        "",
    ]
    with open(os.path.join(HERE, "BENCHMARK_SPEC.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    rng = random.Random(SEED)
    mc_items = harvest_mc_items(rng)
    trap_items = build_classical_trap_probes(rng)
    prod_items = build_production_items(rng)
    trans_items = harvest_translation_passages()

    all_items = mc_items + trap_items + prod_items + trans_items
    out_path = os.path.join(HERE, "syriac_bench.jsonl")
    with open(out_path, "w", encoding="utf-8") as f:
        for it in all_items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")

    write_spec(all_items)
    print(f"Wrote {len(all_items)} items to {out_path}")
    print(f"  MC (course checks): {len(mc_items)}")
    print(f"  MC (classical traps): {len(trap_items)}")
    print(f"  Production (lexical/script): {len(prod_items)}")
    print(f"  Translation passages: {len(trans_items)}")


if __name__ == "__main__":
    main()
