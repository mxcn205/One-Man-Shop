---
name: product-pipeline
description: Run the whole shop process from idea to manufacturer by using the find-product, find-gaps, design-product and find-manufacturer skills in order, within limits the owner sets such as niche, price range and size. Use when the user wants a product found, designed and sourced end to end, asks to run or continue the pipeline, or asks which shop skill does what. For a single stage, use that skill directly.
---

# Product pipeline

| Order | Skill | What it does | Hands over |
|---|---|---|---|
| 1 | [find-product](../find-product/SKILL.md) | Scores product ideas on demand, trend, competition and profit | A ranked shortlist and its top sellers |
| 2 | [find-gaps](../find-gaps/SKILL.md) | Reads reviews for shared complaints nobody has solved | `gaps/candidates.json`, a list only |
| 3 | [design-product](../design-product/SKILL.md) | Designs an original 3D-printable version and checks it against a spec | `design/print.stl` and a passing `report.json` |
| 4 | [find-manufacturer](../find-manufacturer/SKILL.md) | Prices that file at each supplier and chooses one, plus a backup | `design/manufacturer.json` |

Read a stage's own SKILL.md before running it. Its rules apply here too.

## Options
All are optional. Take what the owner said, and state the defaults you used instead of asking about each one.

| Option | Example | Used for |
|---|---|---|
| `--niche` | "trading card accessories" | Which ideas stage 1 considers |
| `--price` | 15-40 | Selling price range per order, in dollars |
| `--max-size` | 100x100x100 | Largest finished size, in mm |
| `--max-grams` | 60 | Heaviest single part |
| `--material`, `--color` | PETG, black | Printing and quotes |
| `--units` | 6 | Items in one customer order |
| `--max-startup` | 100 | Most to spend before the first sale |
| `--profit` | 5 | Least to keep per order. Default is just above break-even |
| `--avoid` | "licensed characters, food contact" | Rejected outright |
| `--gap` | `required`, `optional` or `skip` | Whether the design must fix a complaint |
| `--stop-after` | `product`, `gaps`, `design` | Pause there for the owner |

## Steps
1. Start a run from the project folder. This saves the options in `product-runs/<product>/<date>/run.json`:
   ```bash
   python3 .claude/skills/product-pipeline/scripts/pipeline.py --new "card stand" --niche "trading cards" --price 15-40 --max-size 100x100x100
   ```
   If the product is not known yet, name the run after the niche and set `product` in `run.json` once stage 1 finishes.
2. Ask what comes next, do that stage, and repeat:
   ```bash
   python3 .claude/skills/product-pipeline/scripts/pipeline.py product-runs/<product>/<date>
   ```
   It shows finished stages, any broken limits and the next step.
3. Finish with one short report: the product and its score, the gap, a picture of the design, the chosen manufacturer with price and backup, and what is still unproven.

## Choosing between stages
- **Product:** take the top-ranked idea that is inside every limit. If every idea is `NOT ENOUGH DATA`, say so and ask the owner to pick one; do not present it as a winner. For this pipeline it must also be something one 3D-printed part can do.
- **Gap:** take the top `OPEN GAP` a design can solve. With `required` and no open gap, stop.
- **Design:** go on only after a full pass.
- **Too expensive everywhere:** make the design lighter or quicker to print and repeat stages 3 and 4. Do not raise the price limit without the owner.

## Always
Nothing here signs up, uploads a design, contacts a supplier, lists, orders or pays. Those need the owner's clear yes. A finished run means "worth testing", not "approved to sell".
