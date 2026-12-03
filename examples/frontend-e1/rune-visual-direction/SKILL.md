---
name: rune-visual-direction
description: Use when explicitly selected for visual direction and design specification of a new or substantially redesigned web interface.
license: MIT
metadata:
  author: Rune Contributors (upstream design skill by runedev)
---

# Visual direction

Use this optional workflow alongside the project's engineering guidance. Apply it to a web interface where the task calls for a new visual direction. For backend, documentation, or behavior-only fixes, continue with the existing workflow.

## Before editing the interface

1. Identify the product domain, primary operator task, and existing interface conventions. Pick one visual direction and explain in two sentences how its tone, hierarchy, and density support that task.
2. Write `DESIGN.md` in the assigned output directory. Specify actual type sizes, weights and line heights using available fonts. Define semantic tokens for surfaces, text, borders, accent, focus and statuses, plus a spacing scale and component dimensions. Explain where each color has meaning. Give status a text cue as well.
3. In the same document, sketch the wide and narrow reading order. Record the component anatomy and behavior for the summary, controls, queue and selected detail when applicable. Specify default, hover, focus, selected and disabled treatments where relevant, plus what remains visible in loading, empty and error states and how users recover. Name two design choices you ruled out and the task-specific reasons.
4. Implement against those decisions. Record material deviations and the reason in `DESIGN.md`.

## After implementation

Render the required viewport widths and state fixtures in a provisioned browser. Inspect the longest record, keyboard focus and selection, actual text/surface contrast, and whether each state communicates what happened and what can happen next. Record viewport, state, observation and screenshot path where available in the task's evidence file. When a check cannot run, mark it unverified and say why.

## Attribution

Adapted for AEK from Rune Contributors' core `design` skill by runedev at `44fe8d55e77a40da19db150f6b5b6a4b83551418`. The adaptation condenses the design contract and render checks for local web work. See [license](LICENSE).
