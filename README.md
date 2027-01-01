# trello-board-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/trello-board-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/trello-board-doctor/issues)

A zero-dependency Python CLI that audits a Trello
board CSV export offline. Trello will happily keep a
card overdue in Doing for a month, a card in Done
with half its checklist unticked, the same title
filed twice, labels spelled `Bug` and `bug` as if
they were two labels, archived cards mixed into a
live export, and one in-progress list quietly holding
a third of the open work, and nobody notices until
the board review, the migration, or the status report
stops adding up. Trello's own views chart the board
as recorded. This tool audits the export itself for
the contradictions: duplicate card ids and titles,
stale, very old, unowned, and unlabeled open cards,
overdue cards not marked complete, Done-list
checklist and due-date contradictions, and
checklist and attachment counts that do not add up.

It runs on your own machine, in CI, or inside a
cleanup script, with no account, no API token and no
network. No board data leaves the machine, which
matters when the file is the whole board.

## Try it in your browser

No install needed:
[aamirtechs.github.io/trello-board-doctor](https://aamirtechs.github.io/trello-board-doctor/)
runs the same audit 100% in your browser, with the
bundled sample loaded. Nothing is uploaded.

## Install

Requires Python 3.9 or newer. No dependencies beyond
the standard library.

```bash
pip install trello-board-doctor
```

Or run it straight from the source checkout:

```bash
python3 trello_board_doctor.py examples/sample.csv --as-of 2026-12-25
```

## Input

One card per row, as a paid-plan Trello board export
or a popular export Power-Up writes it. Column sets
vary by exporter, so the only required column is
`Card ID` or `Card Name`; a file with neither is
rejected with exit 2 and the aliases tried are
listed. Optional columns the checks use when present:
`List`, `Description`, `Members`, `Labels`,
`Due Date`, `Due Complete`, `Date Created`,
`Last Activity`, `Checklist` (one combined cell such
as `3/5`, or separate `Checklist Complete` and
`Checklist Total` columns), `Attachments`,
`Card URL`, and `Archived`. Extra columns are
ignored, so a full export works as-is. An optional
column that is absent entirely switches its checks
off instead of flagging every row, and the report
names the skipped checks so a partial export never
reads as a clean full audit.

Header matching is case-insensitive, and underscores,
hyphens, slashes, and parentheses fold to spaces, so
`Due Date`, `due_date`, and `DUE-DATE` all match.
Aliases cover exporter variants: `ID` for the card
id, `Title` or `Name` for the card name, `Status` or
`Column` for the list, `Assignee` for members,
`Tags` for labels, `Deadline` for the due date,
`Created` for the created date, and `Updated` for
last activity.

`Members` and `Labels` are comma joined in one cell.
Checklist progress accepts `3/5`, `3 of 5`, and `60%`,
or the separate complete and total columns.
`Due Complete` and `Archived` accept true and false
words (`true`, `yes`, `1`, `complete`, and their
opposites); an archive date in the `Archived` cell
also reads as archived.

Lists are classified by the words they carry,
because list names are custom: Done, Complete,
Closed, Shipped, and similar read as done lists;
Doing, In Progress, In Review, WIP, and similar read
as in-progress lists; anything else is a plain open
list such as Backlog or To Do.

Dates accept ISO 8601 with or without a timezone and
the forms spreadsheet round trips produce, such as
`Dec 25, 2026`, `25 Dec 2026`, and `25/12/2026`.

Staleness and overdue are judged as of now by
default. `--as-of YYYY-MM-DD` pins the audit date,
which is how the bundled examples are run below so
their numbers never drift.

## Usage

```bash
# Audit a board export (exit 1 if any error is found)
python3 trello_board_doctor.py board-export.csv

# CI gate: fail on warnings too
python3 trello_board_doctor.py board.csv --strict

# A 14 day stale window instead of the default 30
python3 trello_board_doctor.py board.csv --stale-days 14

# Machine-readable findings for a fixing spreadsheet
python3 trello_board_doctor.py board.csv --format csv --out findings.csv
python3 trello_board_doctor.py board.csv --json

# Read from stdin
cat board.csv | python3 trello_board_doctor.py -
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `csv_file` | required | Trello board CSV path, or `-` for stdin |
| `--encoding NAME` | UTF-8 with optional BOM for files | Input encoding for files or piped bytes, e.g. `latin-1` or `cp1252`; output is unchanged |
| `--format text\|json\|csv` | `text` | Report format; csv is one finding per row |
| `--json` | off | Shortcut for `--format json` |
| `--check` | off | CI gate: exit 1 when any error is found |
| `--strict` | off | Exit 1 on warnings as well as errors |
| `--fail-on error\|warning\|never` | `error` | Fail level; `--strict` and `--check` override it |
| `--stale-days DAYS` | `30` | Days with no activity before an open card is stale; exactly this many counts |
| `--as-of YYYY-MM-DD` | now | Judge overdue, staleness, and future dates as of this date |
| `--verbose` | off | Show every finding, not just examples |
| `--max-examples N` | `5` | Example findings per check code in text mode |
| `--out FILE` | stdout | Write the report to a file |

Exit codes: 0 clean at the fail level, 1 findings at
or above the fail level, 2 file or usage error
(missing file, or no Card ID or Card Name column, so
the file is not a Trello board export).

## Example

Real output from the bundled messy sample
(`examples/sample.csv`, 35 data rows, one of them
malformed, so 34 cards), first 55 lines:

```text
trello-board-doctor 1.0.0
Cards: 34  Open: 29  Done: 3  Archived: 2
Audit date: 2026-12-25 00:00  Stale limit: 30 days
Health score: 31/100
Errors: 17  Warnings: 33
Overdue: 5  No members open: 2  Missing labels open: 2
Stale open: 2  Done with incomplete checklist: 1
Busiest member: Ana Ruiz with 8 open cards

By list:
  To Do: 15
  Doing: 10
  Done: 4
  Backlog: 2
  (no list): 1
  In Review: 1
  Shipped: 1

By label:
  ops: 18
  bug: 2
  copy: 2
  release: 2
  Bug: 1
  billing: 1
  data: 1
  docs: 1
  feature: 1
  mobile: 1
  pricing: 1
  research: 1
  support: 1
Overdue aging:
  1-7 days: 2
  8-30 days: 3
  31-90 days: 0
  over 90 days: 0

Hygiene by list:
list                  open stale overdue no members missing labels
To Do                   15     0       1          0              0
Doing                   10     1       3          1              1
Done                     0     0       0          0              0
Backlog                  2     1       0          1              1
(no list)                1     0       0          0              0
In Review                1     0       1          0              0
Shipped                  0     0       0          0              0

Open cards per member:
member                open overdue errors warnings
Ana Ruiz                 8       1      4        6
Maya Chen                7       1      4        4
Tom Reed                 7       2      5        6
Sara Kim                 5       1      2        4
(no members)             2       0      0        6
```

Every finding then prints grouped by code, with the
card id and what is wrong. The sample exits 1. Its
17 errors and 33 warnings cover most checks in the
tool: five overdue open cards, four of them still in
in-progress lists, a duplicate and an empty card id,
an empty title, invalid and future dates, last
activity before the created date, a Done-list card
with an unfinished checklist, checklist progress
that does not add up, negative and unreadable
attachment counts, and a malformed row, plus warnings
for stale and very old cards, cards with no members
or no labels, a duplicate open title, label
spellings differing only by case, a duplicate label,
a missing description on an active card, a missing
list, a missing created date, missing and broken
card URLs, due dates before created dates, a
completed checklist and a completed due flag on
cards still in open lists, Done-list cards with a
future due date or an incomplete due flag, archived
cards in the export, an unreadable due-complete
flag, and a WIP-heavy Doing list.

The other bundled examples:

* `examples/clean.csv`: 10 cards, 0 errors, 0
  warnings, health 100/100, exit 0. It covers open
  cards across Backlog, To Do, Doing, and In Review,
  and Done cards with complete checklists and due
  dates marked complete.
* `examples/warnings-only.csv`: 12 cards, 0 errors,
  15 warnings (a stale and very old card, a card with
  no members and no labels, a duplicate open title,
  label case variants, a duplicate label, a missing
  description on an active card, a completed
  checklist and a completed due flag on open cards,
  a Done-list card with a future due date and an
  incomplete due flag, an archived card, a missing
  created date, and a missing card URL), health
  75/100, exit 0 by default and exit 1 with
  `--strict`.

## What it checks

Errors:

* `overdue-open`: due date passed, the card is still
  in an open list, and the due date is not marked
  complete, with the days overdue. Due exactly on
  the audit date is not overdue.
* `duplicate-card-id`: the same card id exported
  twice, the classic merged export duplication.
  Compared case-insensitively.
* `empty-card-id`: a row with no card id, reported
  by its row number.
* `empty-title`: an empty title or a bare placeholder
  such as TBD, so the card cannot be searched or
  triaged by title.
* `invalid-date`, `future-date`: a date that does not
  parse, or a created or last activity date after
  the audit date. A future due date is a plan, never
  flagged.
* `activity-before-created`: last activity before
  the created date, so the card was touched before
  it existed.
* `done-list-incomplete-checklist`: a card in a
  done-like list whose checklist is not complete, so
  the list says shipped and the checklist says
  otherwise.
* `invalid-checklist`: checklist progress that does
  not add up, such as 6/5, a percent over 100, or an
  unreadable value.
* `invalid-attachments`: an attachments count that
  is negative, fractional, or not a number.
* `malformed-row`: more or fewer cells than the
  header, the sign of an unquoted comma shifting the
  columns. The row is skipped and reported.

Warnings:

* `overdue-in-progress`: an overdue card still
  sitting in an in-progress list, so late work is
  blocking the active stage. Reported on top of the
  `overdue-open` error.
* `stale-open`: open and no activity for at least
  `--stale-days` (default 30, exactly 30 counts).
  Falls back to the created date when there is no
  last activity date.
* `very-old-open`: open and created at least 90 days
  before the audit date, even if it was touched
  recently.
* `no-members-open`: open with no members, so nobody
  owns the next step.
* `missing-labels-open`: open with no labels, so
  label filters and reports never count it.
* `missing-description-active`: a card in an
  in-progress list with no description, so whoever
  picks it up starts from the title alone.
* `missing-list`: an open card with no list, so
  board views hide it while counts still include it.
* `duplicate-title-open`: the same normalized title
  on another open card, so the board carries the
  same work twice. The first open card is the
  original; later ones are flagged against it. Done
  and archived duplicates are history, often
  recurring work, and never flagged.
* `label-case-variants`: one label spelled with
  different cases across the file, such as `Bug` and
  `bug`, so label filters split one label into
  several. One whole-file finding per label.
* `duplicate-label`: the same label twice on one
  card, by case.
* `done-list-future-due`: a card in a done-like list
  whose due date is still in the future, so it was
  moved to done before its own deadline.
* `done-list-due-incomplete`: a card in a done-like
  list whose due date is explicitly not marked
  complete, so due-date reports still count it as
  unfinished.
* `due-complete-not-done`: the due date is marked
  complete but the card still sits in an open list.
* `checklist-complete-not-done`: the checklist is
  complete but the card still sits in an open list,
  so finished work inflates the open lists.
* `archived-in-export`: an archived card mixed into
  this export, so board counts include dead work.
* `missing-card-url`, `invalid-card-url`: no Card
  URL, so the row cannot be traced back to the live
  card, or a value that is not a web address.
* `unknown-due-complete`: a Due Complete value that
  reads as neither true nor false.
* `missing-created-date`, `due-before-created`: a
  card whose age cannot be judged, or a due date
  before the card was created.
* `wip-heavy-list`: an in-progress list holding at
  least 8 open cards and over a third of all open
  cards, so work piles up in one stage instead of
  flowing to done.

The summary also prints open, done, and archived
counts, overdue, no-members, missing-labels, stale,
and done-with-incomplete-checklist counts, the
busiest member, by-list and by-label breakdowns
(the list distribution), overdue aging buckets (1-7,
8-30, 31-90, and over 90 days), an
open-cards-per-member table with overdue counts, a
per-card health table ranked riskiest first (risk
score 10 per error and 3 per warning; HIGH at 20 or
more, MEDIUM at 6 or more), findings by code, and
the skipped checks when optional columns are absent.

When `List` or an alias is present, `Hygiene by list`
counts only open cards, in the same order as `By list`.
Blank cells appear under `(no list)`. Lists with only
done or archived cards show zeros. In JSON,
`summary.by_list_hygiene` maps each list name to
`open`, `stale`, `overdue`, `no_members`, and
`missing_labels` counts. Without a list column,
both the table and the JSON key are omitted.

## Health score

```text
health = max(0, 100 - (100 * errors + 20 * warnings) // cards)
```

One error per card scores 0. A clean file scores
100. The score is a triage number for comparing
exports over time, not a grade.

## Judgment calls

* Open state reads the list and the archive flag: a
  card in a done-like list, or archived, is not open
  work. The due-complete flag alone does not close a
  card still sitting in an open list; that mismatch
  draws its own warning instead, and the card still
  counts as open.
* Lists are classified by their words, not matched
  against one board layout. A list the tool cannot
  read as done or in-progress is a plain open list,
  because guessing whether "Frobnicate" means done
  would invent findings.
* Missing-field warnings judge open cards only. A
  Done card with no members or labels is history;
  flagging it would bury the open work that still
  needs decisions. Missing and broken card URLs are
  the exception: they warn on every non-archived
  card, because tracing a row back to the live card
  matters for done work too.
* Duplicate titles are a warning, not an error, and
  only among open cards. Recurring work can share a
  title on purpose, so the merge decision is a human
  one.
* An overdue card in a Done list is not double
  flagged as overdue; the Done-list due warnings
  cover it, because the fix is marking the due date
  complete or moving the card back, not chasing late
  work.
* A blank Due Complete cell is no information, not
  an explicit false, so only an explicit false on a
  Done-list card warns. A value that reads as
  neither true nor false warns on its own.
* Thresholds are inclusive: exactly 30 days silent
  is stale, exactly 90 days old is very old. The
  stale limit is configurable with `--stale-days`.
  A WIP-heavy list needs at least 8 open cards and
  over a third of the open board, so small boards
  are never flagged for one busy list.
* Optional columns that are absent entirely switch
  their checks off: no Members column means no
  no-member findings, and likewise for labels,
  checklist, attachments, URL, and the rest. The
  report names the skipped checks.
* The audit date defaults to now, and `--as-of` pins
  it, so a scheduled export can be re-audited later
  with the same answer.

## Development

```bash
python3 -m unittest discover -s tests
```

145 tests, zero dependencies. Examples live in
`examples/` and are covered by the test suite, so the
numbers in this README cannot drift silently.

## License

MIT. Copyright (c) 2026 Amir Hussain.
