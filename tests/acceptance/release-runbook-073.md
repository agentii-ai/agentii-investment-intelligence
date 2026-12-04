# Spec 073 release runbook

Run from the kit root (`agentii-investment-intelligence/`). This runbook assumes the
monorepo layout (`specs/` is a sibling of the kit). Do not commit or push unless the owner
asks; stay on `main`.

## 0. Confirm ownership

The active-feature pointer is shared by every session in the monorepo. Confirm that no other
feature is being released at the same time.

```bash
cd /Users/frank/A/agenzym
cat .specify/feature.json
git branch --show-current          # must be main
```

## 1. Activate 073

Only do this when 073 owns the release window. It overwrites the shared pointer:

```bash
printf '%s\n' '{"feature_directory": "specs/073-financial-xlsx-pptx"}' \
  > /Users/frank/A/agenzym/.specify/feature.json
cat /Users/frank/A/agenzym/.specify/feature.json
```

## 2. Preflight (must fail closed on a wrong pointer)

```bash
cd /Users/frank/A/agenzym/agentii-investment-intelligence
bash tests/acceptance/preflight_073.sh
```

Expected: the wrapper prints no mismatch error and the opt-in pointer test passes. If it
exits **2**, stop: another feature owns the pointer; do not release 073 against that state.

## 3. Full verification

```bash
./.venv/bin/python -m pytest -q
./.venv/bin/python scripts/check.py
```

Expected: 0 failed tests; `check.py` reports `0 issues` and its current examination count.
Record the exact counts in `tests/acceptance/release-checklist.md`.

## 4. Build real artifacts

```bash
export AGENTII_WORKSPACE_ROOT=/tmp/office-073-release
rm -rf "$AGENTII_WORKSPACE_ROOT" && mkdir -p "$AGENTII_WORKSPACE_ROOT"
cp tests/fixtures/office/workbooks/3-statement.json \
   tests/fixtures/office/workbooks/dcf.json \
   tests/fixtures/office/workbooks/deck-model.xlsx \
   tests/fixtures/office/slide-plans/pitch-12.json \
   "$AGENTII_WORKSPACE_ROOT/"

python scripts/office_cli.py build-xlsx --spec 3-statement.json \
  --out ACME_3-statement.xlsx --template house-3statement
python scripts/office_cli.py build-xlsx --spec dcf.json \
  --out ACME_DCF.xlsx --template house-dcf
python scripts/office_cli.py build-pptx --spec pitch-12.json \
  --model deck-model.xlsx --out ACME_pitch.pptx --template house-pitch-deck

python scripts/office_cli.py audit-xlsx --path ACME_DCF.xlsx \
  --out ACME_DCF_audit.json
python scripts/office_cli.py check-pptx --path ACME_pitch.pptx \
  --render-dir render --json
python scripts/office_cli.py manifest verify --path ACME_3-statement.xlsx --json
python scripts/office_cli.py manifest verify --path ACME_DCF.xlsx --json
python scripts/office_cli.py manifest verify --path ACME_pitch.pptx --json
```

Expected: audit has 0 critical/important/minor findings; `check-pptx` has 0 issues; every
manifest verifies and is version **1.1** with an `environment` block.

## 5. Office acceptance

Open the three artifacts manually in Excel/PowerPoint 16.95.1. Record file, date, version,
result in `tests/acceptance/office-acceptance.md`.

- Excel: no repair prompt; `Checks` recalculates TRUE/PASS; edit one input and confirm a
  dependent formula recalculates.
- PowerPoint: no repair prompt; edit a title, a table cell and a chart series; read the
  speaker notes.
- A failure is reported as failed, not delivered.

## 6. PowerPoint reference render (SC-012)

Export the deck to PDF/PNG from PowerPoint manually (Office AppleScript currently returns
`-600`), then compare:

```bash
python scripts/office_cli.py check-pptx --path ACME_pitch.pptx \
  --render-dir render --reference-render-dir powerpoint-render
```

Until that reference set exists, SC-012 remains **not_run**; do not claim 0.95 fidelity.

## 7. Declared measurement gaps

Keep these explicitly `not_run` unless their evidence exists:

- **SC-012** — PowerPoint reference render set.
- **SC-018** — analyst pilot (5–8 human analysts; see `analyst-pilot-protocol.md`).
- **SC-024** — real agent benchmark; the 119/119 reference sweep is `reference_only`.

## 8. Restore the pointer

If 073 was activated only for this release and another feature owns the next window, restore
that feature's pointer after recording the evidence. Do not leave a stale 073 pointer behind.

## 9. Evidence and commit policy

Update `tests/acceptance/office-acceptance.md` and `tests/acceptance/release-checklist.md`
with measured results only. Keep `main`; do not commit or push unless the owner asks.
