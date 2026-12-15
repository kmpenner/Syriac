# Classical Syriac Diagnostic Benchmark: results

Run 2026-12-15 through OpenRouter. All 14 models used reasoning effort `minimal`, and every endpoint accepted it. Temperature 0, 6 concurrent calls per model, all 14 models run at the same time. There are 293 items: 251 multiple-choice (12 of them classical-Syriac trap items), 39 production items (Syriac to English and English to Syriac), and 3 translation passages. The translation passages are logged for review but not scored. Scores are the percentage of the 290 auto-graded items answered correctly. Cost is what OpenRouter reported for the answers. Latency is the median time for one item, retries included; wall is the time for the whole run. No API errors and no unparsed answers.

| Model | Score | Traps | Cost | Median latency | Wall |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `openai/gpt-6.1-sol` | 99.7% | 92% | $0.139 | 1.8 s | 123 s |
| `openai/gpt-6-astra` | 99.3% | 92% | $0.651 | 1.2 s | 82 s |
| `google/gemini-4-neon` | 99.3% | 100% | $1.167 | 3.9 s | 224 s |
| `anthropic/claude-fable-5.1` | 99.3% | 100% | $0.771 | 0.8 s | 46 s |
| `google/gemini-4-carbon` | 99.0% | 92% | $0.278 | 4.2 s | 261 s |
| `google/gemini-3.1-pro-preview` | 99.0% | 92% | $0.762 | 3.5 s | 200 s |
| `google/gemini-4-argon` | 98.6% | 100% | $0.209 | 2.4 s | 125 s |
| `google/gemini-3.7-flash` | 98.6% | 83% | $0.177 | 2.2 s | 125 s |
| `openai/gpt-6.2-sol` | 97.9% | 83% | $0.097 | 0.8 s | 43 s |
| `anthropic/claude-opus-4.8` | 97.9% | 83% | $0.330 | 0.8 s | 48 s |
| `anthropic/claude-fable-5.2` | 97.9% | 100% | $0.831 | 2.0 s | 115 s |
| `meta/muse-spark-1.3-contributor` | 95.9% | 92% | $0.018 | 3.1 s | 179 s |
| `deepseek/deepseek-v4-flash` | 93.8% | 67% | $0.036 | 1.7 s | 130 s |
| `meta/muse-ember-1.1:free` | 89.7% | 67% | $0.000 | 1.8 s | 102 s |

Total cost: $5.47.

Earlier runs on 2026-12-14 sent no reasoning setting, so each model ran at its provider's default. They recorded no effort, cost or timing, and up to four calls per model timed out and were counted wrong. They are superseded by this run. The multiple-choice grader now also reads an answer letter given in bold or on the last line after an explanation; earlier it scored those answers as wrong.

Reproduce:

```bash
python3 benchmark/run_benchmark.py --provider openrouter --model <model> --effort minimal --workers 6
```
