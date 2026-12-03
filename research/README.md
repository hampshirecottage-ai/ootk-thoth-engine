# Research: how AIs read the OOTK prompt

These four scripts are the evidence behind the prompt's shape: which parts it keeps, the lean
layout, and the Book T timing rule. The site and the `ootk` command never run them. Their
findings are summarised on the site's [How it works](https://tarotthoth.com/method#tested)
page, under "What the tests show".

| Script | Round | Calls an AI? |
|---|---|---|
| `ai_check.py` | Builds the test prompts (full, cut short, one planted error, cards only) and a truth file for each, from `tests/fixtures/reference_cards.json` | No |
| `ai_score.py` | Sends those prompts, has an AI list the claims each answer makes, then scores the claims against the truth files with plain code | Yes (`run`, `extract`, `pilot`) |
| `ai_parts.py` | Leave-one-out: the same readings with each prompt part switched off, and with the correspondences scrambled, to see which parts an AI leans on | Yes |
| `ai_lean.py` | Side by side: the old full layout, the same with the timing rule, and today's lean layout | Yes |

Rounds that call an AI need the `aicheck` extra and a key:

```bash
pip install -e ".[aicheck]"
export ANTHROPIC_API_KEY=...
python research/ai_check.py build --out output/ai_check/build   # free: prompts and truth files only
python research/ai_score.py pilot                               # costs API credits
```

Answers are readings, so write them under `output/` (ignored by git), never into the repository.
The tests in `tests/test_ai_*.py` run these scripts without calling any AI, so they keep
working as the engine changes.
