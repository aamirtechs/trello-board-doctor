# Changelog

## 1.0.0 - 2026-12-25

Initial release.

* Offline audit of one Trello board CSV export, one
  card per row, from a paid-plan board export or a
  popular export Power-Up. Only the Card ID or Card
  Name column is required; a file with neither is
  rejected with exit 2 and the aliases tried are
  listed. Header matching is case-insensitive and
  folds underscores, hyphens, slashes, and
  parentheses to spaces, so due_date and DUE-DATE
  match. Aliases cover exporter variants such as ID,
  Title, Status, Column, Assignee, Tags, Deadline,
  Created, and Updated. Absent optional columns
  switch their checks off, and the report names the
  skipped checks. Extra columns are ignored.
* Members and labels are comma joined in one cell.
  Checklist progress reads one combined cell (3/5,
  3 of 5, or 60%) or separate complete and total
  columns. Due Complete and Archived accept true and
  false words; an archive date in the Archived cell
  also reads as archived.
* Lists are classified by the words they carry
  (Done, Complete, Closed, Shipped read as done
  lists; Doing, In Progress, In Review, WIP read as
  in-progress lists; anything else is a plain open
  list), because list names are custom.
* Errors: overdue open cards not marked complete,
  with days overdue, duplicate and empty card ids,
  empty or placeholder titles, invalid dates, future
  created and last activity dates (a future due date
  is a plan, never flagged), last activity before
  the created date, Done-list cards with incomplete
  checklists, checklist progress that does not add
  up, negative or unreadable attachment counts,
  malformed rows.
* Warnings: overdue cards in in-progress lists,
  stale open cards (no activity for at least
  `--stale-days`, default 30, exactly 30 counts),
  very old open cards (created at least 90 days
  ago), open cards with no members or no labels,
  missing descriptions on active cards, missing
  lists, duplicate open titles, label case variants
  across the file, duplicate labels on one card,
  Done-list cards with a future due date or an
  incomplete due flag, completed due flags and
  completed checklists on cards still in open lists,
  archived cards in the export, missing and broken
  card URLs, unreadable due-complete flags, missing
  created dates, due dates before created dates,
  WIP-heavy in-progress lists (at least 8 open cards
  and over a third of the open board).
* Dates accept ISO 8601 with or without a timezone
  and the forms spreadsheet round trips produce, such
  as Dec 25, 2026 and 25/12/2026.
* Report: cards, open, done, and archived counts,
  health score (100 minus (100 times errors plus 20
  times warnings) divided by cards, floored at 0),
  audit date and stale limit, overdue, no-members,
  missing-labels, stale, and
  done-with-incomplete-checklist counts, busiest
  member, skipped checks, by-list and by-label
  breakdowns, overdue aging buckets, open cards per
  member with overdue counts, per-card health table
  ranked riskiest first, findings by code, findings
  grouped by code.
* Flags: `--format text|json|csv`, `--json`,
  `--check`, `--strict`, `--fail-on error|warning|never`,
  `--stale-days`, `--as-of`, `--verbose`,
  `--max-examples`, `--out`. Exit codes 0 clean at the
  fail level, 1 findings at or above it, 2 file or
  usage error.
* Examples: `examples/clean.csv` (10 cards, health
  100, exit 0), `examples/warnings-only.csv` (12
  cards, 0 errors, 15 warnings, health 75, exit 0 by
  default and 1 with `--strict`), `examples/sample.csv`
  (35 data rows, one malformed, 34 cards, 17 errors,
  33 warnings, health 31, exit 1), all run with
  `--as-of 2026-12-25`.
* Judgment calls: open state reads the list and the
  archive flag, and the due-complete flag alone does
  not close a card in an open list; lists classified
  by their words, never guessed; missing-field
  warnings judge open cards only, except card URLs;
  duplicate titles warn and only among open cards;
  an overdue card in a Done list draws the Done-list
  due warnings, not an overdue error; a blank Due
  Complete cell is no information, only an explicit
  false warns.
* Browser demo at
  https://aamirtechs.github.io/trello-board-doctor/
  with the sample preloaded, running fully in the
  browser with a report matching the CLI.
* Zero dependencies, Python 3.9 or newer. 138 tests.
