# E1 paired dashboard trial

[BRIEF.md](BRIEF.md) is the exact dashboard brief for both arms. Use the byte-identical [full-stack profile](../../src/aek/assets/profiles/full-stack.md) in both. This folder contains the treatment source and trial protocol. The two dashboard builds are produced in fresh operator-run sessions.

## Prepare both arms

Create two isolated project directories outside the AEK checkout and each other. Use the same AEK build from the E1 checkout, the same project ID, and the same init flags in each. For the source checkout, put its absolute `src` directory on `PYTHONPATH` and use `python3 -m aek` if the installed entry point does not run that checkout's code.

```sh
aek --root "$trial_root" init --id e1-queue --profile full-stack --provider codex --no-notion-mcp --no-central
```

In both roots put identical copies of `BRIEF.md` at the root and use the generated `.aek/PROFILE.md`. Create an empty `output/` directory in each. Confirm the briefs, profiles, generated base instructions, available browser and other tools match. Keep this protocol, audit, critique rubric and the sibling run outside both sessions' working context. Keep host extensions, memory, additional skills and network unavailable in both builders. Use the same Codex version, exact model, reasoning effort, tool permissions, and output budget. Use 8,000 generated tokens and 15 minutes per arm, or choose and record a common limit before either launch if the runner requires different limits. If the host lacks a hard output-token cap, use the same written budget and time limit and report the lack of enforcement.

## Opt in on the treatment root

Copy `rune-visual-direction/`, `inspection.json`, and `cases.json` from this folder into `frontend-e1/` inside the treatment root. Leave them out of the baseline. From the treatment root:

```sh
aek skills inspect rune-visual-direction --source frontend-e1/rune-visual-direction --data frontend-e1/inspection.json
aek skills evaluate rune-visual-direction --data frontend-e1/cases.json
aek skills install rune-visual-direction --provider codex
```

Compare the inventory in the preview against [qualification evidence](QUALIFICATION.md). The operator reviews the preview and substitutes its exact digest for `$install_digest` below. Digests bind to the current checkout and evaluation.

```sh
aek skills approve rune-visual-direction --action install --provider codex --approve "$install_digest" --approved-by "$operator"
aek skills install rune-visual-direction --provider codex --approve "$install_digest"
aek skills find "rune visual direction" --provider codex
cmp frontend-e1/rune-visual-direction/SKILL.md .agents/skills/rune-visual-direction/SKILL.md
cmp frontend-e1/rune-visual-direction/LICENSE .agents/skills/rune-visual-direction/LICENSE
```

Use the exact installed `.agents/skills/rune-visual-direction/SKILL.md` via explicit Codex skill selection in treatment only. Do not also paste the source or add a prose summary. Verify discovery when opening the fresh session. If explicit selection or byte matching fails, resolve it before starting either trial. The treatment adds the design artifact and verification instructions contained in those installed bytes, so their cost is part of the treatment.

To opt out, run `aek skills disable rune-visual-direction --provider codex` for the preview, approve its digest with `aek skills approve rune-visual-direction --action disable --provider codex --approve "$disable_digest" --approved-by "$operator"`, then run `aek skills disable rune-visual-direction --provider codex --approve "$disable_digest"`. Open a fresh session to verify the skill is absent. A fresh baseline installation needs no disable operation.

## Run the pair

Use two fresh sessions. Randomize launch order and record it. Send this exact text to both, and attach only the native skill selection described above to treatment.

> Read BRIEF.md and .aek/PROFILE.md. Build the dashboard from the brief in output/. Work independently and use the available local browser to collect the requested evidence.

Give both one run under the same output budget and time allowance. Stop each at completion or the shared limit. Record interruptions and whether the run reached the limit. Freeze each output and save the corresponding session log separately. Give the reviewer anonymous labels and the runnable outputs, with arm metadata, build logs and design notes held back until scoring is complete. If the skill outputs reveal the arm, record that unblinding.

## Evaluate the frozen outputs

The prediction is that the treatment improves grouping or hierarchy for this dashboard without losing any functional passes. Equal or worse visual judgments, or loss of functional coverage, fail to support the prediction for this pair. Preserve individual results and trade-offs.

Run the same browser/version, zoom, viewports and sequence on the two files. Mark each check pass, fail or unverified, with observed result and evidence. Collect default, selected detail and fixture screenshots at both widths where possible.

1. Open from disk. Confirm eight records, counts of 3 Pass, 2 Fail, 1 Running and 2 Queued, and V-081 selected with its evidence. Check for console errors, failed loads and external requests.
2. Set Fail, then search for `rOwAn`. Expect one match, V-085, and cleared initial detail. Select V-085 and check that its full name and correct evidence are readable. Verify summary counts stay fixed.
3. Search for `no-such-run`. Check the no-match message, reset path and no stale detail. Reset and confirm the full queue returns.
4. Open `#loading`, `#empty` and `#error` directly. Verify clear state text, no stale results and successful Retry back to the full default queue.
5. Repeat key actions at 320 and 1440 CSS px with keyboard only. Confirm focus order, visible focus, control activation, accessible labels, dynamic state feedback and access to the long name and detail without page-level horizontal overflow. Record announcement checks as unverified if assistive technology is unavailable.

Separately apply [the manual critique rubric](critique/RUBRIC.md). Keep its ratings and comments separate from browser checks. Unblind after both reviews are recorded. Report the two browser result sets, the per-dimension judgments, model and settings, actual usage if available, and deviations. Pay attention to stochastic variation, reviewer preference, additional context and design-document workload, tool availability, ordering and any budget differences. One pair can inform Aditya's E2 decision for this task. It cannot establish general effectiveness or isolate which instruction caused an outcome.
