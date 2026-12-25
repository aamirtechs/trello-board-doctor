# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Read re-saved exports in other encodings

Title: Add an --encoding flag for latin-1 and windows-1252 exports

Description: The export is opened as UTF-8 only, so a
board file re-saved by a spreadsheet in latin-1 or
windows-1252, which is how accented member names and
card titles often arrive from a European Excel, fails
with a decode error and cannot be audited at all. Add
an `--encoding NAME` flag that opens the CSV with the
named encoding instead, so those exports audit with
the names intact. UTF-8 with an optional byte order
mark stays the default.

Difficulty: Easy

Acceptance criteria: a latin-1 fixture with an
accented member name audits cleanly with
`--encoding latin-1` and the name prints intact; the
same fixture without the flag exits 2 with a clean
decode error instead of a traceback; an unknown
encoding name is a usage error with exit 2; running
without the flag on the
three bundled examples is byte-identical to today;
tests cover the latin-1, default and unknown cases.

## 2. Add a second-file diff mode

Title: Add a diff mode comparing two board exports

Description: Add a `--diff OLD.csv` flag that
compares two exports by card id and reports cards
added, cards removed, and cards whose list, members,
labels, checklist progress, or due date changed
since the old export. A weekly board clean then
answers "what got done, what went stale, and what
did the cleanup actually close" without a
spreadsheet VLOOKUP session. The normal audit of the
new file still runs.

Difficulty: Medium

Acceptance criteria: diffing the sample against the
clean file lists the added and removed card ids; a
list or member change on a shared id is reported
with old and new values; JSON gains a `diff` block;
running without `--diff` is byte-identical to today;
tests cover added, removed, changed and unchanged.

## 3. Report hygiene by list

Title: Break stale, overdue and unowned counts down by list

Description: The summary counts cards by list and by
label, and counts stale, overdue, and unowned cards
overall, but not where they live, so one neglected
list hides inside the total. Report per list: open
cards, stale, overdue, no members, and missing
labels, in the text and JSON reports. That is the
table that decides which list to clean first.

Difficulty: Easy

Acceptance criteria: a fixture with two lists
reports the exact per-list counts; files without the
list column report exactly as before; JSON gains a
`by_list_hygiene` block only when the column exists;
tests cover the two-list fixture and the absent
column.

## 4. Make the WIP-heavy threshold configurable

Title: Add --wip-min and --wip-share flags for larger boards

Description: The WIP-heavy list warning uses a fixed
floor of 8 open cards and over a third of the open
board, so a large board with a legitimately busy
Doing list, or a small team that wants a tighter
limit, cannot tune it. Add `--wip-min N` and
`--wip-share PERCENT` flags defaulting to 8 and 33
so today's reports do not change, and mention the
flags in the warning message when non-default values
are in use.

Difficulty: Easy

Acceptance criteria: the bundled sample warns by
default and is quiet on that check with
`--wip-min 20`; a negative `--wip-min` or a
`--wip-share` outside 0 to 100 exits 2; the three
bundled examples otherwise report exactly as before;
tests cover the default, the raised floor, and the
invalid flag values.
