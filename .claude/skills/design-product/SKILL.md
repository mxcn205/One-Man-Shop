---
name: design-product
description: Design an original 3D-printable version of a product, using successful products as references and optionally closing a gap found by find-gaps, then check the finished file against a written spec and slice it with Bambu Studio. Use when the user asks to design, model or make a 3D version of a product, turn a product idea or gap into an STL or 3MF, or change an existing design. Not for choosing a product (find-product) or a supplier (find-manufacturer).
---

# Design a product

Turn a chosen product into an original part that prints reliably. The shape is written in Python with `scripts/solid.py`. **Bambu Studio cannot model from the command line**, so it does the slicing, weight, time and support checks, and saves a `print.3mf` the owner can open in it.

## Rules
- **Inspired by, never copied.** Take ideas such as proportions, slot sizes and what reviewers praise. Never download, trace, remix or measure someone's file to reproduce it. Avoid logos, characters, brand names and distinctive decoration. Many model licences forbid commercial use.
- **The spec comes first and is not loosened to make a design pass.** Change a requirement only for a reason you can state, and tell the owner.
- **Measure the file, not the code.** A part that looks right can still be wrong.
- No outside size is certain. List every guess under `assumptions`.
- Passing the check does not prove strength, fit or legal clearance. Only a real print and the owner's own rights check do.

## Steps

### 1. Study what already sells
Use the top sellers in `product-research/<product>/<date>/listings.csv`, plus popular printable designs such as MakerWorld (downloads and ratings show demand). Pick 3-5. For each, record a link, the evidence that it does well, one thing to learn and one thing to avoid.

If `gaps/candidates.json` exists, take the top `OPEN GAP` that a design can solve cheaply. Using none is fine; say why.

### 2. Write the spec
```bash
python3 .claude/skills/design-product/scripts/check.py --new product-runs/<run>/design
```
Fill in `spec.json`, in mm. x is left to right, y is front to back, z is up.

| Field | Meaning |
|---|---|
| `references`, `different_because`, `gap_addressed` | Where the idea came from and what is new |
| `max_size`, `max_grams`, `max_hours`, `supports_allowed` | Limits. Weight and hours drive the price |
| `print_turn` | How to turn the part for printing, such as `["y", -90]` to lay it on its side |
| `measure` | Key dimensions. From point `at`, along a direction, the space must be `solid` or `empty` for `min` to `max` mm |
| `fits` | Real items that must fit: `size`, where the middle of the bottom back edge sits (`at`), backward `tilt`, weight, and `min_tip_angle` |
| `assumptions` | Anything not measured in real life |

Turn every promise into a check: each slot, clearance and wall, and the gap's fix. Good defaults: walls at least 1.6 mm, 0.4-0.5 mm clearance around rigid items, overhangs under 45 degrees.

### 3. Build in small steps
Write `build.py` in the design folder, with named dimensions at the top. See the top of `solid.py` for the shapes. After **every** change:

```bash
python3 product-runs/<run>/design/build.py
python3 .claude/skills/design-product/scripts/check.py product-runs/<run>/design --quick
```
Then open `views.png` and look at it. Fix failures before adding anything else.

### 4. Full check
Run `check.py` without `--quick`. It checks that the file is closed and in one piece, measures it, tests every item for fit, support and tipping, slices it, and saves `report.json`. Any later change to the files cancels the pass, and `find-manufacturer` will refuse the design.

### 5. Report
Show `views.png` and give: what it does differently, which references shaped it, weight and print time, the assumptions, and what a test print must confirm. Files: `part.stl` (as used), `print.stl` (as printed), `print.3mf` (Bambu Studio).

Test the tools with `scripts/test_design.py`.
