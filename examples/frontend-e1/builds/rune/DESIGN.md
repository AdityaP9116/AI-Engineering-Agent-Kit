# Visual direction

An engineer scans the verification queue, combines filters to isolate a run, then opens its evidence. The interface uses a warm paper background, a large serif title, and compact sans-serif controls and rows to give the screen a clear editorial hierarchy while keeping all eight records easy to scan.

There are no existing interface components in this checkout. Native search, select, and button controls set the interaction conventions.

## Type, color and spacing

| Role | Specification |
| --- | --- |
| Page title | Georgia, 56 px / 1.02, 400. At narrow widths 40 px / 1.04 |
| Panel headings | Georgia, 25 px / 1.15, 400 |
| Selected check | Georgia, 31 px / 1.12, 400 |
| Interface and evidence | System sans-serif, 14 px / 1.45, 400 |
| Check names and control labels | System sans-serif, 14 px / 1.4, 600 |
| Metadata | System sans-serif, 12 px / 1.45, 600 for source and result counts, 700 for column and detail labels |
| Status pills | System sans-serif, 12 px / 1.3, 700 |
| Run IDs | System monospace, 12 px / 1.4, 600 |
| Counts | Georgia, 34 px / 1, 400 |

| Token | Value and role |
| --- | --- |
| Canvas, surface, muted surface | `#f6f4ef` for the page, `#fffdfa` for panels, `#f0ede6` for the column header |
| Ink and secondary ink | `#211c27` for primary content, `#625b67` for supporting labels and metadata |
| Borders and control outlines | `#ded9d1` for structural dividers, `#8a818e` for input boundaries |
| Accent and selection | `#52317a` identifies the selected run and links it visually to the detail panel. `#f1eaf8` is the selected and evidence surface |
| Keyboard focus | `#6332a0`, 2 px outline with 2 px offset. Queue rows use an inset outline |
| Pass | `#245139` on `#e7f0e8` |
| Fail | `#8a3434` on `#f8e7e4` |
| Running | `#69430f` on `#f7edda` |
| Queued | `#4e4a65` on `#eeebf4` |

Use a 4, 8, 12, 16, 20, 24, 32, 40 px spacing scale. The desktop content rail is at most 1280 px, with a 24 px gap between the queue and the detail panel. Controls are at least 44 px high and desktop queue rows start at 51 px. The longest title can wrap and expand its row.

## Reading order and behavior

- Wide layout: masthead, page title, four status totals, then a queue panel and a run detail panel side by side. Within the queue, the heading and result count precede search, status, and the aligned ID, check, status and owner columns.
- Narrow layout: masthead, title, a two-by-two summary, queue and detail. At phone widths the controls stack, and each row puts its ID and status above its wrapped check and owner. Activating a narrow row moves focus to the detail heading. A return button restores focus to the selected row.
- Summary: four fixed categories with colored dots, text labels and full-queue totals. The counts use zero for an empty source and a dash when the source is pending or unavailable.
- Controls: visible labels, native keyboard behavior, defined hover borders and an outline on keyboard focus. During fixture states the controls remain visible and are disabled.
- Queue: one button per record. Hover adds a warm tint. Selection adds a lavender surface, violet inset rule, and pressed state. Filtering preserves the selection while it stays visible.
- Detail: run ID, full check name, status, owner and a separate tinted evidence block. With no selection, show a short prompt. During simulated loading, source-empty, and error states the queue replaces the rows with a state message and the detail shows its placeholder. Error includes Retry. Searches without matches include Reset filters.
- Ruled out a chart summary because four labeled totals are directly comparable at a glance. Ruled out a modal detail view because desktop operators need to keep the queue in view when reading evidence.
