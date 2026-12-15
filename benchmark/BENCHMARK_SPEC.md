# Classical Syriac Diagnostic LLM Benchmark Specification

Generated from *The Acts of Mar Yukhannan* (RELS Syriac course: Lessons 0-12, `syriac_vocabulary.tsv`, and Module 1/2/Final unseen passages).

**Total items:** 293

## Breakdown by Task Format

| Format | Count | Scoring Method |
| :--- | ---: | :--- |
| `mc` (Multiple Choice, 4-way) | 251 | Exact letter match (A-D) |
| `production` (Open-ended Lexical/Script) | 39 | Normalized string / token overlap |
| `translation` (Unseen Passage Translation) | 3 | Sentence-level rubric / LLM judge (or human) |

## Breakdown by Diagnostic Skill

| Skill Dimension | Count |
| :--- | ---: |
| `classical_trap_diagnostics` | 12 |
| `derived_stems` | 44 |
| `noun_morphology` | 35 |
| `script_orthography` | 12 |
| `syntax_production_e2s` | 13 |
| `syntax_translation` | 81 |
| `verbal_morphology_peal` | 41 |
| `verbal_suffixes` | 16 |
| `vocabulary_lexicon` | 28 |
| `weak_verbs` | 11 |

## Breakdown by Module

| Module | Coverage | Count |
| :--- | :--- | ---: |
| Module 1 | Lessons 0-4 (Script, Nouns, Peal Present/Past, Suffixes) | 113 |
| Module 2 | Lessons 5-8 (Aphel, Paael, Weak Roots, Imperfect) | 87 |
| Module 3 | Lessons 9-12 (Imperatives, Passives, Verbal Suffixes, Syntax) | 93 |

## Breakdown by Lesson

| Lesson | Count |
| :--- | ---: |
| Lesson 00 | 11 |
| Lesson 01 | 28 |
| Lesson 02 | 24 |
| Lesson 03 | 24 |
| Lesson 04 | 26 |
| Lesson 05 | 28 |
| Lesson 06 | 22 |
| Lesson 07 | 18 |
| Lesson 08 | 19 |
| Lesson 09 | 24 |
| Lesson 10 | 26 |
| Lesson 11 | 23 |
| Lesson 12 | 20 |

## Usage

```bash
# Rebuild benchmark dataset from course sources
python3 benchmark/build_benchmark.py

# Dry-run (verifies pipeline & report generation without API calls)
python3 benchmark/run_benchmark.py --dry-run

# Evaluate a model via OpenRouter (requires OPENROUTER_API_KEY)
python3 benchmark/run_benchmark.py --provider openrouter --model google/gemini-2.5-pro

# Evaluate a model via Simon Willison's llm CLI
python3 benchmark/run_benchmark.py --provider llm --model claude-3.7-sonnet
```
