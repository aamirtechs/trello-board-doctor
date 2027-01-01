"""Tests for trello_board_doctor."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import trello_board_doctor as doctor

AS_OF = datetime(2026, 12, 25, tzinfo=timezone.utc)
EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")

HEADER = ["Card ID", "List", "Card Name", "Description",
          "Members", "Labels", "Due Date", "Due Complete",
          "Date Created", "Last Activity", "Checklist",
          "Attachments", "Card URL", "Archived"]
HEADER_LINE = ",".join(HEADER)


def make_row(**overrides):
    """One clean open card row, with field overrides."""
    row = {
        "id": "C101", "list": "Doing",
        "title": "Fix login redirect",
        "desc": "Users land on the home page.",
        "members": "Sara Kim", "labels": "bug",
        "due": "2026-12-30", "due_complete": "false",
        "created": "2026-12-15", "activity": "2026-12-22",
        "checklist": "1/3", "attachments": "1",
        "url": "https://trello.com/c/c101",
        "archived": "false",
    }
    row.update(overrides)
    cells = [row[key] for key in (
        "id", "list", "title", "desc", "members", "labels",
        "due", "due_complete", "created", "activity",
        "checklist", "attachments", "url", "archived")]
    out = []
    for value in cells:
        value = str(value)
        if "," in value or '"' in value:
            value = '"%s"' % value.replace('"', '""')
        out.append(value)
    return ",".join(out)


def audit_text(text, **opt_overrides):
    opts = doctor.default_opts()
    opts.update(opt_overrides)
    cards, findings = doctor.parse_csv_text(text, AS_OF)
    findings.extend(doctor.audit(cards, AS_OF, opts))
    return cards, findings


def audit_rows(rows, **opt_overrides):
    return audit_text(HEADER_LINE + "\n" + "\n".join(rows) + "\n",
                      **opt_overrides)


def codes(findings):
    return [item.code for item in findings]


class TestParsingHelpers(unittest.TestCase):
    def test_parse_timestamp_iso_z(self):
        parsed = doctor.parse_timestamp("2026-12-12T09:30:00Z")
        self.assertEqual(parsed.hour, 9)
        self.assertEqual(parsed.tzinfo, timezone.utc)

    def test_parse_timestamp_iso_offset(self):
        parsed = doctor.parse_timestamp("2026-12-12T09:30:00+02:00")
        self.assertEqual(parsed.utcoffset().total_seconds(), 7200)

    def test_parse_timestamp_space_form(self):
        parsed = doctor.parse_timestamp("2026-12-12 09:30")
        self.assertEqual((parsed.day, parsed.minute), (12, 30))

    def test_parse_timestamp_date_only(self):
        self.assertEqual(doctor.parse_timestamp("2026-12-12").hour, 0)

    def test_parse_timestamp_us_long_form(self):
        parsed = doctor.parse_timestamp("Dec 25, 2026")
        self.assertEqual((parsed.month, parsed.day), (12, 25))

    def test_parse_timestamp_full_month(self):
        parsed = doctor.parse_timestamp("December 25, 2026")
        self.assertEqual((parsed.month, parsed.day), (12, 25))

    def test_parse_timestamp_day_month_year(self):
        parsed = doctor.parse_timestamp("25 Dec 2026")
        self.assertEqual((parsed.month, parsed.day), (12, 25))

    def test_parse_timestamp_slash_day_first(self):
        parsed = doctor.parse_timestamp("25/12/2026")
        self.assertEqual((parsed.month, parsed.day), (12, 25))

    def test_parse_timestamp_slash_month_first(self):
        parsed = doctor.parse_timestamp("12/25/2026")
        self.assertEqual((parsed.month, parsed.day), (12, 25))

    def test_parse_timestamp_invalid(self):
        self.assertIsNone(doctor.parse_timestamp("not-a-date"))
        self.assertIsNone(doctor.parse_timestamp(""))
        self.assertIsNone(doctor.parse_timestamp(None))

    def test_normalize_header_folds_separators(self):
        self.assertEqual(doctor.normalize_header("Due_Date"),
                         "due date")
        self.assertEqual(doctor.normalize_header("DUE-DATE"),
                         "due date")
        self.assertEqual(doctor.normalize_header(" Card ID "),
                         "card id")

    def test_normalize_title(self):
        self.assertEqual(
            doctor.normalize_title("Fix login redirect!"),
            doctor.normalize_title("fix-login-redirect"))

    def test_placeholder_titles(self):
        for title in ("", "TBD", "Untitled", "test", "New Card"):
            self.assertTrue(doctor.is_placeholder_title(title))
        self.assertFalse(doctor.is_placeholder_title("Ship it"))

    def test_classify_list_done_words(self):
        for name in ("Done", "Complete", "Closed", "Shipped",
                     "Done this week"):
            self.assertEqual(doctor.classify_list(name), "done")

    def test_classify_list_in_progress_words(self):
        for name in ("Doing", "In Progress", "In Review", "WIP"):
            self.assertEqual(doctor.classify_list(name),
                             "in-progress")

    def test_classify_list_open_and_missing(self):
        self.assertEqual(doctor.classify_list("Backlog"), "open")
        self.assertEqual(doctor.classify_list("To Do"), "open")
        self.assertEqual(doctor.classify_list(""), "missing")
        self.assertEqual(doctor.classify_list(None), "missing")

    def test_split_list_cell(self):
        self.assertEqual(doctor.split_list_cell("Ana, Sara; Tom"),
                         ["Ana", "Sara", "Tom"])
        self.assertEqual(doctor.split_list_cell(""), [])
        self.assertEqual(doctor.split_list_cell(None), [])

    def test_parse_bool_true_words(self):
        for value in ("true", "Yes", "1", "complete", "checked"):
            self.assertIs(doctor.parse_bool(value), True)

    def test_parse_bool_false_words(self):
        for value in ("false", "No", "0", "incomplete"):
            self.assertIs(doctor.parse_bool(value), False)

    def test_parse_bool_unknown_and_blank(self):
        self.assertIsNone(doctor.parse_bool("maybe"))
        self.assertIsNone(doctor.parse_bool(""))
        self.assertIsNone(doctor.parse_bool(None))

    def test_parse_count(self):
        self.assertEqual(doctor.parse_count("3"), (3, False))
        self.assertEqual(doctor.parse_count(""), (None, False))
        self.assertEqual(doctor.parse_count("-1"), (None, True))
        self.assertEqual(doctor.parse_count("1.5"), (None, True))
        self.assertEqual(doctor.parse_count("many"), (None, True))

    def test_parse_checklist_fraction(self):
        self.assertEqual(doctor.parse_checklist("3/5"),
                         (3, 5, None, False))
        self.assertEqual(doctor.parse_checklist("3 of 5"),
                         (3, 5, None, False))

    def test_parse_checklist_percent(self):
        self.assertEqual(doctor.parse_checklist("60%"),
                         (None, None, 60.0, False))
        self.assertEqual(doctor.parse_checklist("120%"),
                         (None, None, None, True))

    def test_parse_checklist_blank_and_invalid(self):
        self.assertEqual(doctor.parse_checklist(""),
                         (None, None, None, False))
        self.assertEqual(doctor.parse_checklist("half"),
                         (None, None, None, True))


class TestHeaderAliases(unittest.TestCase):
    def test_alias_headers_read(self):
        text = ("ID,Status,Title,Members,Labels,Deadline\n"
                "C1,Doing,Fix login,Sara Kim,bug,2026-12-20\n")
        cards, findings = audit_text(text)
        self.assertEqual(len(cards), 1)
        self.assertIn("overdue-open", codes(findings))

    def test_underscore_headers_read(self):
        text = ("card_id,list,card_name,due_date\n"
                "C1,Doing,Fix login,2026-12-20\n")
        cards, findings = audit_text(text)
        self.assertIn("overdue-open", codes(findings))

    def test_title_only_file_accepted(self):
        cards, findings = audit_text("Card Name\nFix login\n")
        self.assertEqual(len(cards), 1)

    def test_id_only_file_accepted(self):
        cards, findings = audit_text("Card ID\nC1\n")
        self.assertEqual(len(cards), 1)

    def test_no_id_or_title_rejected(self):
        with self.assertRaises(ValueError):
            doctor.parse_csv_text("Foo,Bar\n1,2\n", AS_OF)

    def test_empty_file_rejected(self):
        with self.assertRaises(ValueError):
            doctor.parse_csv_text("", AS_OF)

    def test_extra_columns_ignored(self):
        text = HEADER_LINE + ",Custom Field\n" \
            + make_row() + ",whatever\n"
        cards, findings = audit_text(text)
        self.assertEqual(codes(findings), [])

    def test_absent_columns_skip_checks(self):
        text = "Card ID,Card Name\nC1,Fix login\n"
        cards, findings = audit_text(text)
        self.assertEqual(codes(findings), [])
        summary = doctor.summarize(cards, findings, AS_OF)
        self.assertTrue(summary["skipped_checks"])
        self.assertTrue(any("no-member" in note
                            for note in summary["skipped_checks"]))

    def test_full_header_skips_nothing(self):
        cards, findings = audit_rows([make_row()])
        summary = doctor.summarize(cards, findings, AS_OF)
        self.assertEqual(summary["skipped_checks"], [])

    def test_bom_header_read(self):
        cards, findings = audit_text(
            "\ufeff" + HEADER_LINE + "\n" + make_row() + "\n")
        self.assertEqual(len(cards), 1)
        self.assertEqual(codes(findings), [])

    def test_blank_rows_skipped(self):
        cards, findings = audit_text(
            HEADER_LINE + "\n\n" + make_row() + "\n\n")
        self.assertEqual(len(cards), 1)


class TestRowErrors(unittest.TestCase):
    def test_clean_row_no_findings(self):
        cards, findings = audit_rows([make_row()])
        self.assertEqual(codes(findings), [])

    def test_malformed_row_skipped_and_reported(self):
        cards, findings = audit_text(
            HEADER_LINE + "\nC1,Doing,Only three\n")
        self.assertEqual(len(cards), 0)
        self.assertEqual(codes(findings), ["malformed-row"])
        self.assertEqual(findings[0].severity, "error")

    def test_duplicate_card_id(self):
        cards, findings = audit_rows([
            make_row(), make_row(title="Another card")])
        self.assertIn("duplicate-card-id", codes(findings))

    def test_duplicate_card_id_case_insensitive(self):
        cards, findings = audit_rows([
            make_row(), make_row(id="c101", title="Another")])
        self.assertIn("duplicate-card-id", codes(findings))

    def test_empty_card_id(self):
        cards, findings = audit_rows([make_row(id="")])
        self.assertIn("empty-card-id", codes(findings))
        self.assertEqual(cards[0]["card_id"], "row 2")

    def test_blank_title(self):
        cards, findings = audit_rows([make_row(title="")])
        self.assertIn("empty-title", codes(findings))

    def test_placeholder_title(self):
        cards, findings = audit_rows([make_row(title="TBD")])
        self.assertIn("empty-title", codes(findings))

    def test_invalid_due_date(self):
        cards, findings = audit_rows([make_row(due="next Friday")])
        self.assertIn("invalid-date", codes(findings))

    def test_invalid_created_date(self):
        cards, findings = audit_rows([make_row(created="soon")])
        self.assertIn("invalid-date", codes(findings))

    def test_future_created_date(self):
        cards, findings = audit_rows([
            make_row(created="2027-01-01", activity="2027-01-02")])
        self.assertIn("future-date", codes(findings))

    def test_future_due_date_not_flagged(self):
        cards, findings = audit_rows([make_row(due="2027-06-01")])
        self.assertNotIn("future-date", codes(findings))

    def test_future_activity_date(self):
        cards, findings = audit_rows([make_row(activity="2027-01-01")])
        self.assertIn("future-date", codes(findings))

    def test_activity_before_created(self):
        cards, findings = audit_rows([make_row(activity="2026-12-10")])
        self.assertIn("activity-before-created", codes(findings))

    def test_due_before_created(self):
        cards, findings = audit_rows([
            make_row(due="2026-12-01", due_complete="true")])
        self.assertIn("due-before-created", codes(findings))

    def test_missing_created_date(self):
        cards, findings = audit_rows([make_row(created="")])
        self.assertIn("missing-created-date", codes(findings))

    def test_invalid_checklist_over_total(self):
        cards, findings = audit_rows([make_row(checklist="6/5")])
        self.assertIn("invalid-checklist", codes(findings))

    def test_invalid_checklist_word(self):
        cards, findings = audit_rows([make_row(checklist="half")])
        self.assertIn("invalid-checklist", codes(findings))

    def test_invalid_attachments_negative(self):
        cards, findings = audit_rows([make_row(attachments="-2")])
        self.assertIn("invalid-attachments", codes(findings))

    def test_invalid_attachments_word(self):
        cards, findings = audit_rows([make_row(attachments="many")])
        self.assertIn("invalid-attachments", codes(findings))

    def test_zero_attachments_ok(self):
        cards, findings = audit_rows([make_row(attachments="0")])
        self.assertEqual(codes(findings), [])

    def test_separate_checklist_columns(self):
        text = ("Card ID,List,Card Name,Checklist Complete,"
                "Checklist Total\nC1,Done,Ship it,2,5\n")
        cards, findings = audit_text(text)
        self.assertIn("done-list-incomplete-checklist",
                      codes(findings))

    def test_separate_checklist_columns_complete(self):
        text = ("Card ID,List,Card Name,Checklist Complete,"
                "Checklist Total\nC1,To Do,Ship it,5,5\n")
        cards, findings = audit_text(text)
        self.assertIn("checklist-complete-not-done",
                      codes(findings))

    def test_separate_checklist_columns_invalid(self):
        text = ("Card ID,List,Card Name,Checklist Complete,"
                "Checklist Total\nC1,To Do,Ship it,x,5\n")
        cards, findings = audit_text(text)
        self.assertIn("invalid-checklist", codes(findings))

    def test_percent_checklist_incomplete_in_done(self):
        cards, findings = audit_rows([
            make_row(list="Done", checklist="60%",
                     due="2026-12-20", due_complete="true")])
        self.assertIn("done-list-incomplete-checklist",
                      codes(findings))

    def test_percent_checklist_complete_open(self):
        cards, findings = audit_rows([make_row(checklist="100%")])
        self.assertIn("checklist-complete-not-done",
                      codes(findings))

    def test_empty_checklist_unknown(self):
        cards, findings = audit_rows([
            make_row(list="Done", checklist="0/0",
                     due="2026-12-20", due_complete="true")])
        self.assertNotIn("done-list-incomplete-checklist",
                         codes(findings))


class TestOverdueAndDone(unittest.TestCase):
    def test_overdue_open(self):
        cards, findings = audit_rows([make_row(due="2026-12-20")])
        self.assertIn("overdue-open", codes(findings))
        overdue = [f for f in findings
                   if f.code == "overdue-open"][0]
        self.assertIn("5 days overdue", overdue.message)

    def test_due_on_audit_date_not_overdue(self):
        cards, findings = audit_rows([make_row(due="2026-12-25")])
        self.assertNotIn("overdue-open", codes(findings))

    def test_overdue_marked_complete_not_flagged(self):
        cards, findings = audit_rows([
            make_row(due="2026-12-20", due_complete="true")])
        self.assertNotIn("overdue-open", codes(findings))

    def test_overdue_in_done_list_not_overdue(self):
        cards, findings = audit_rows([
            make_row(list="Done", due="2026-12-20",
                     checklist="3/3")])
        self.assertNotIn("overdue-open", codes(findings))
        self.assertIn("done-list-due-incomplete", codes(findings))

    def test_overdue_archived_not_flagged(self):
        cards, findings = audit_rows([
            make_row(due="2026-12-20", archived="true")])
        self.assertNotIn("overdue-open", codes(findings))
        self.assertIn("archived-in-export", codes(findings))

    def test_overdue_in_progress_extra_warning(self):
        cards, findings = audit_rows([make_row(due="2026-12-20")])
        self.assertIn("overdue-in-progress", codes(findings))

    def test_overdue_in_todo_no_extra_warning(self):
        cards, findings = audit_rows([
            make_row(list="To Do", due="2026-12-20")])
        self.assertIn("overdue-open", codes(findings))
        self.assertNotIn("overdue-in-progress", codes(findings))

    def test_done_list_incomplete_checklist(self):
        cards, findings = audit_rows([
            make_row(list="Done", checklist="2/5",
                     due="2026-12-20", due_complete="true")])
        finding = [f for f in findings
                   if f.code == "done-list-incomplete-checklist"][0]
        self.assertEqual(finding.severity, "error")

    def test_done_list_future_due(self):
        cards, findings = audit_rows([
            make_row(list="Done", checklist="3/3",
                     due="2027-01-20", due_complete="true")])
        self.assertIn("done-list-future-due", codes(findings))

    def test_done_list_due_incomplete(self):
        cards, findings = audit_rows([
            make_row(list="Shipped", checklist="3/3",
                     due="2026-12-20", due_complete="false")])
        self.assertIn("done-list-due-incomplete", codes(findings))

    def test_done_list_blank_flag_not_flagged(self):
        cards, findings = audit_rows([
            make_row(list="Done", checklist="3/3",
                     due="2026-12-20", due_complete="")])
        self.assertNotIn("done-list-due-incomplete",
                         codes(findings))

    def test_due_complete_not_done(self):
        cards, findings = audit_rows([
            make_row(list="To Do", due_complete="true")])
        self.assertIn("due-complete-not-done", codes(findings))

    def test_checklist_complete_not_done(self):
        cards, findings = audit_rows([make_row(checklist="3/3")])
        self.assertIn("checklist-complete-not-done",
                      codes(findings))

    def test_unknown_due_complete(self):
        cards, findings = audit_rows([make_row(due_complete="maybe")])
        self.assertIn("unknown-due-complete", codes(findings))

    def test_archived_date_value_counts(self):
        cards, findings = audit_rows([make_row(archived="2026-12-20")])
        self.assertTrue(cards[0]["is_archived"])
        self.assertIn("archived-in-export", codes(findings))

    def test_archived_card_not_open(self):
        cards, findings = audit_rows([
            make_row(archived="true", members="", labels="")])
        self.assertFalse(cards[0]["is_open"])
        self.assertNotIn("no-members-open", codes(findings))


class TestOpenHygiene(unittest.TestCase):
    def test_stale_open(self):
        cards, findings = audit_rows([make_row(activity="2026-11-01")])
        self.assertIn("stale-open", codes(findings))

    def test_stale_exactly_limit_counts(self):
        cards, findings = audit_rows([make_row(activity="2026-11-25")])
        self.assertIn("stale-open", codes(findings))

    def test_stale_one_day_short(self):
        cards, findings = audit_rows([make_row(activity="2026-11-26")])
        self.assertNotIn("stale-open", codes(findings))

    def test_stale_custom_days(self):
        cards, findings = audit_rows(
            [make_row(activity="2026-12-10")], stale_days=14)
        self.assertIn("stale-open", codes(findings))

    def test_stale_falls_back_to_created(self):
        cards, findings = audit_rows([
            make_row(created="2026-11-01", activity="")])
        self.assertIn("stale-open", codes(findings))

    def test_stale_done_card_not_flagged(self):
        cards, findings = audit_rows([
            make_row(list="Done", checklist="3/3",
                     due="2026-11-01", due_complete="true",
                     created="2026-10-01", activity="2026-11-01")])
        self.assertNotIn("stale-open", codes(findings))

    def test_very_old_open(self):
        cards, findings = audit_rows([
            make_row(created="2026-08-01", activity="2026-12-22")])
        self.assertIn("very-old-open", codes(findings))
        self.assertNotIn("stale-open", codes(findings))

    def test_very_old_exactly_90_days(self):
        cards, findings = audit_rows([
            make_row(created="2026-09-26", activity="2026-12-22")])
        self.assertIn("very-old-open", codes(findings))

    def test_no_members_open(self):
        cards, findings = audit_rows([make_row(members="")])
        self.assertIn("no-members-open", codes(findings))

    def test_no_members_word(self):
        cards, findings = audit_rows([make_row(members="Unassigned")])
        self.assertIn("no-members-open", codes(findings))

    def test_multiple_members_ok(self):
        cards, findings = audit_rows([
            make_row(members="Sara Kim, Tom Reed")])
        self.assertEqual(codes(findings), [])
        self.assertEqual(cards[0]["members"],
                         ["Sara Kim", "Tom Reed"])

    def test_missing_labels_open(self):
        cards, findings = audit_rows([make_row(labels="")])
        self.assertIn("missing-labels-open", codes(findings))

    def test_missing_labels_done_not_flagged(self):
        cards, findings = audit_rows([
            make_row(list="Done", labels="", checklist="3/3",
                     due="2026-12-20", due_complete="true")])
        self.assertNotIn("missing-labels-open", codes(findings))

    def test_missing_description_active(self):
        cards, findings = audit_rows([make_row(desc="")])
        self.assertIn("missing-description-active",
                      codes(findings))

    def test_missing_description_todo_not_flagged(self):
        cards, findings = audit_rows([
            make_row(list="To Do", desc="")])
        self.assertNotIn("missing-description-active",
                         codes(findings))

    def test_missing_list(self):
        cards, findings = audit_rows([make_row(list="")])
        self.assertIn("missing-list", codes(findings))

    def test_missing_card_url(self):
        cards, findings = audit_rows([make_row(url="")])
        self.assertIn("missing-card-url", codes(findings))

    def test_invalid_card_url(self):
        cards, findings = audit_rows([
            make_row(url="trello.com/c/c101")])
        self.assertIn("invalid-card-url", codes(findings))

    def test_duplicate_label_on_card(self):
        cards, findings = audit_rows([make_row(labels="ops; Ops")])
        self.assertIn("duplicate-label", codes(findings))

    def test_duplicate_title_open(self):
        cards, findings = audit_rows([
            make_row(), make_row(id="C102")])
        self.assertIn("duplicate-title-open", codes(findings))

    def test_duplicate_title_done_not_flagged(self):
        cards, findings = audit_rows([
            make_row(),
            make_row(id="C102", list="Done", checklist="3/3",
                     due="2026-12-20", due_complete="true")])
        self.assertNotIn("duplicate-title-open", codes(findings))

    def test_duplicate_title_normalized(self):
        cards, findings = audit_rows([
            make_row(), make_row(id="C102",
                                 title="FIX LOGIN REDIRECT!")])
        self.assertIn("duplicate-title-open", codes(findings))

    def test_label_case_variants(self):
        cards, findings = audit_rows([
            make_row(labels="bug"),
            make_row(id="C102", title="Other card", labels="Bug")])
        self.assertIn("label-case-variants", codes(findings))
        finding = [f for f in findings
                   if f.code == "label-case-variants"][0]
        self.assertEqual(finding.card, "board")

    def test_label_same_case_no_variant(self):
        cards, findings = audit_rows([
            make_row(labels="bug"),
            make_row(id="C102", title="Other card", labels="bug")])
        self.assertNotIn("label-case-variants", codes(findings))

    def test_wip_heavy_list(self):
        rows = [make_row(id="C%d" % i, title="Card %d" % i)
                for i in range(10)]
        rows += [make_row(id="D%d" % i, list="To Do",
                          title="Todo %d" % i) for i in range(5)]
        cards, findings = audit_rows(rows)
        self.assertIn("wip-heavy-list", codes(findings))

    def test_wip_small_list_not_flagged(self):
        rows = [make_row(id="C%d" % i, title="Card %d" % i)
                for i in range(7)]
        cards, findings = audit_rows(rows)
        self.assertNotIn("wip-heavy-list", codes(findings))

    def test_wip_share_not_flagged(self):
        rows = [make_row(id="C%d" % i, title="Card %d" % i)
                for i in range(8)]
        rows += [make_row(id="D%d" % i, list="To Do",
                          title="Todo %d" % i) for i in range(20)]
        cards, findings = audit_rows(rows)
        self.assertNotIn("wip-heavy-list", codes(findings))


class TestSummaryAndRender(unittest.TestCase):
    def test_health_score_formula(self):
        cards, findings = audit_rows([
            make_row(due="2026-12-20"),
            make_row(id="C102", title="Other", members="")])
        summary = doctor.summarize(cards, findings, AS_OF)
        expected = max(0, 100 - (100 * summary["errors"]
                                 + 20 * summary["warnings"]) // 2)
        self.assertEqual(summary["health_score"], expected)

    def test_health_floor_zero(self):
        rows = [make_row(id="C%d" % i, title="Card %d" % i,
                         due="2026-12-01") for i in range(5)]
        cards, findings = audit_rows(rows)
        summary = doctor.summarize(cards, findings, AS_OF)
        self.assertEqual(summary["health_score"], 0)

    def test_summary_counts(self):
        cards, findings = audit_rows([
            make_row(),
            make_row(id="C102", title="Done card", list="Done",
                     checklist="3/3", due="2026-12-20",
                     due_complete="true"),
            make_row(id="C103", title="Old card",
                     archived="true")])
        summary = doctor.summarize(cards, findings, AS_OF)
        self.assertEqual(summary["cards"], 3)
        self.assertEqual(summary["open_cards"], 1)
        self.assertEqual(summary["done_cards"], 1)
        self.assertEqual(summary["archived_cards"], 1)

    def test_by_list_and_label(self):
        cards, findings = audit_rows([
            make_row(), make_row(id="C102", title="Other",
                                 list="To Do", labels="ops")])
        summary = doctor.summarize(cards, findings, AS_OF)
        self.assertEqual(summary["by_list"]["Doing"], 1)
        self.assertEqual(summary["by_label"]["bug"], 1)

    def test_hygiene_by_list(self):
        text = ("ID,List,Members,Labels,Due Date,Due Complete,"
                "Created,Last Activity,Archived\n"
                "C1,Doing,none,bug,2026-12-24,false,2026-12-01,2026-12-11,false\n"
                "C2,Doing,,ops,2026-12-20,true,2026-12-01,2026-12-22,false\n"
                "C3,Doing,Ana,ops,2026-12-25,false,2026-12-01,,false\n"
                "C4,Doing,,,2026-12-20,false,2026-12-01,,true\n"
                "C5,Backlog,Tom,,2026-12-22,false,2026-12-09,2026-12-18,false\n"
                "C6,Backlog,Sue,ops,2026-12-23,false,2026-12-10,2026-12-20,false\n")
        opts = doctor.default_opts()
        opts["stale_days"] = 14
        cards, findings = audit_text(text, **opts)
        summary = doctor.summarize(cards, findings, AS_OF, opts)
        report = json.loads(doctor.render_json(summary, findings, AS_OF))
        self.assertEqual(report["summary"]["by_list_hygiene"], {
            "Doing": {"open": 3, "stale": 2, "overdue": 1,
                      "no_members": 2, "missing_labels": 0},
            "Backlog": {"open": 2, "stale": 0, "overdue": 2,
                        "no_members": 0, "missing_labels": 1},
        })
        lines = doctor.render_text(summary, findings, opts, AS_OF).splitlines()
        start = lines.index("Hygiene by list:") + 1
        self.assertEqual([line.split() for line in lines[start:start + 3]], [
            ["list", "open", "stale", "overdue", "no", "members", "missing", "labels"],
            ["Doing", "3", "2", "1", "2", "0"],
            ["Backlog", "2", "0", "2", "0", "1"],
        ])

    def test_hygiene_list_alias_and_blank_list(self):
        cards, findings = audit_text("ID,Status\nC1,\nC2,Done\n")
        summary = doctor.summarize(cards, findings, AS_OF)
        self.assertEqual(summary["by_list_hygiene"], {
            "(no list)": {"open": 1, "stale": 0, "overdue": 0,
                          "no_members": 0, "missing_labels": 0},
            "Done": {"open": 0, "stale": 0, "overdue": 0,
                     "no_members": 0, "missing_labels": 0},
        })

    def test_hygiene_without_list_column(self):
        cards, findings = audit_text("ID,Members,Labels,Due Date\n"
                                     "C1,,,2026-12-20\n")
        summary = doctor.summarize(cards, findings, AS_OF)
        report = json.loads(doctor.render_json(summary, findings, AS_OF))
        self.assertNotIn("by_list_hygiene", report["summary"])
        self.assertEqual(report["summary"]["by_list"], {})
        text = doctor.render_text(summary, findings, doctor.default_opts(), AS_OF)
        self.assertNotIn("Hygiene by list:", text)
        self.assertIn("Overdue: 1  No members open: 1  Missing labels open: 1", text)

    def test_hygiene_header_only(self):
        cards, findings = audit_text("ID,List\n")
        summary = doctor.summarize(cards, findings, AS_OF)
        self.assertEqual(summary["by_list_hygiene"], {})

    def test_overdue_aging_buckets(self):
        cards, findings = audit_rows([
            make_row(due="2026-12-20"),
            make_row(id="C102", title="Older", due="2026-09-01",
                     created="2026-08-01")])
        summary = doctor.summarize(cards, findings, AS_OF)
        self.assertEqual(summary["overdue_aging"]["1-7 days"], 1)
        self.assertEqual(
            summary["overdue_aging"]["over 90 days"], 1)

    def test_busiest_member(self):
        cards, findings = audit_rows([
            make_row(), make_row(id="C102", title="Other"),
            make_row(id="C103", title="Third",
                     members="Tom Reed")])
        summary = doctor.summarize(cards, findings, AS_OF)
        self.assertEqual(summary["busiest_member"]["member"],
                         "Sara Kim")
        self.assertEqual(summary["busiest_member"]["open"], 2)

    def test_per_card_risk(self):
        cards, findings = audit_rows([make_row(due="2026-12-20")])
        summary = doctor.summarize(cards, findings, AS_OF)
        entry = summary["per_card"][0]
        self.assertEqual(entry["errors"], 1)
        self.assertEqual(entry["risk"], "MEDIUM")

    def test_risk_levels(self):
        self.assertEqual(doctor.risk_level(20), "HIGH")
        self.assertEqual(doctor.risk_level(6), "MEDIUM")
        self.assertEqual(doctor.risk_level(0), "LOW")

    def test_render_text_sections(self):
        cards, findings = audit_rows([make_row(due="2026-12-20")])
        summary = doctor.summarize(cards, findings, AS_OF)
        text = doctor.render_text(summary, findings,
                                  doctor.default_opts(), AS_OF)
        for needle in ("trello-board-doctor 1.0.0",
                       "Health score:", "By list:",
                       "Per-card health table",
                       "Findings by code:", "overdue-open"):
            self.assertIn(needle, text)

    def test_render_text_clean(self):
        cards, findings = audit_rows([make_row()])
        summary = doctor.summarize(cards, findings, AS_OF)
        text = doctor.render_text(summary, findings,
                                  doctor.default_opts(), AS_OF)
        self.assertIn("No findings. This export is clean.", text)

    def test_render_text_skipped_checks(self):
        cards, findings = audit_text("Card ID,Card Name\nC1,Fix\n")
        summary = doctor.summarize(cards, findings, AS_OF)
        text = doctor.render_text(summary, findings,
                                  doctor.default_opts(), AS_OF)
        self.assertIn("Skipped checks (column absent):", text)

    def test_render_text_max_examples(self):
        rows = [make_row(id="C%d" % i, title="Card %d" % i,
                         members="") for i in range(8)]
        cards, findings = audit_rows(rows)
        summary = doctor.summarize(cards, findings, AS_OF)
        opts = doctor.default_opts()
        opts["max_examples"] = 2
        text = doctor.render_text(summary, findings, opts, AS_OF)
        self.assertIn("and 6 more (use --verbose)", text)

    def test_render_json(self):
        cards, findings = audit_rows([make_row(due="2026-12-20")])
        summary = doctor.summarize(cards, findings, AS_OF)
        report = json.loads(doctor.render_json(summary, findings,
                                               AS_OF))
        self.assertEqual(report["tool"], "trello-board-doctor")
        self.assertEqual(report["summary"]["errors"], 1)
        self.assertEqual(report["findings"][0]["code"],
                         "overdue-in-progress"
                         if report["findings"][0]["code"]
                         == "overdue-in-progress"
                         else "overdue-open")

    def test_render_csv(self):
        cards, findings = audit_rows([make_row(due="2026-12-20")])
        text = doctor.render_csv(findings)
        self.assertTrue(text.startswith("card,code,severity"))
        self.assertIn("overdue-open", text)


class TestCli(unittest.TestCase):
    def run_cli(self, argv):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = doctor.main(argv)
        return code, out.getvalue(), err.getvalue()

    def write_temp(self, text):
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".csv", delete=False)
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def test_legacy_encoding_preserves_member_names(self):
        data = HEADER_LINE + "\n" + make_row(members="Ana García") + "\n"
        path = self.write_temp("")
        with open(path, "wb") as handle:
            handle.write(data.encode("latin-1"))
        args = [path, "--as-of", "2026-12-25"]
        code, output, _ = self.run_cli(args + ["--encoding", "latin-1"])
        self.assertEqual(code, 0)
        self.assertIn("Ana García", output)
        code, _, err = self.run_cli(args)
        self.assertEqual(code, 2)
        self.assertIn("decode", err)

    def test_unknown_input_encoding_exits_two(self):
        code, _, err = self.run_cli([os.path.join(EXAMPLES, "clean.csv"),
                                     "--encoding", "not-an-encoding"])
        self.assertEqual(code, 2)
        self.assertIn("not-an-encoding", err)

    def test_stdin_accepts_windows_1252(self):
        data = HEADER_LINE + "\n" + make_row(members="Sam Œil") + "\n"
        result = subprocess.run([sys.executable, "-X", "utf8", doctor.__file__, "-", "--encoding",
                                 "cp1252", "--as-of", "2026-12-25"],
                                input=data.encode("cp1252"), capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Sam Œil", result.stdout.decode())

    def test_clean_exit_0(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        code, out, err = self.run_cli([path, "--as-of", "2026-12-25"])
        self.assertEqual(code, 0)
        self.assertIn("Health score: 100/100", out)

    def test_error_exit_1(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(due="2026-12-20") + "\n")
        code, out, err = self.run_cli([path, "--as-of", "2026-12-25"])
        self.assertEqual(code, 1)

    def test_warning_exit_0_default(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(members="") + "\n")
        code, out, err = self.run_cli([path, "--as-of", "2026-12-25"])
        self.assertEqual(code, 0)

    def test_warning_exit_1_strict(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(members="") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-25", "--strict"])
        self.assertEqual(code, 1)

    def test_check_flag(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(due="2026-12-20") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-25", "--check"])
        self.assertEqual(code, 1)

    def test_fail_on_never(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(due="2026-12-20") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-25", "--fail-on", "never"])
        self.assertEqual(code, 0)

    def test_fail_on_warning(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(members="") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-25",
             "--fail-on", "warning"])
        self.assertEqual(code, 1)

    def test_strict_overrides_fail_on_never(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(members="") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-25", "--strict",
             "--fail-on", "never"])
        self.assertEqual(code, 1)

    def test_missing_file_exit_2(self):
        code, out, err = self.run_cli(["/no/such/file.csv"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_bad_as_of_exit_2(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        code, out, err = self.run_cli([path, "--as-of", "banana"])
        self.assertEqual(code, 2)

    def test_negative_stale_days_exit_2(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        code, out, err = self.run_cli([path, "--stale-days", "-1"])
        self.assertEqual(code, 2)

    def test_negative_max_examples_exit_2(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        code, out, err = self.run_cli([path, "--max-examples", "-1"])
        self.assertEqual(code, 2)

    def test_json_flag(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-25", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["tool"],
                         "trello-board-doctor")

    def test_format_csv(self):
        path = self.write_temp(
            HEADER_LINE + "\n" + make_row(due="2026-12-20") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-25", "--format", "csv"])
        self.assertTrue(out.startswith("card,code,severity"))

    def test_out_file(self):
        path = self.write_temp(HEADER_LINE + "\n" + make_row() + "\n")
        out_path = path + ".txt"
        self.addCleanup(lambda: os.path.exists(out_path)
                        and os.unlink(out_path))
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-25", "--out", out_path])
        self.assertEqual(code, 0)
        with open(out_path) as handle:
            self.assertIn("Health score: 100/100", handle.read())

    def test_stale_days_flag(self):
        path = self.write_temp(
            HEADER_LINE + "\n"
            + make_row(activity="2026-12-10") + "\n")
        code, out, err = self.run_cli(
            [path, "--as-of", "2026-12-25", "--stale-days", "14"])
        self.assertIn("stale-open", out)


class TestExamples(unittest.TestCase):
    def run_example(self, name, extra=None):
        argv = [os.path.join(EXAMPLES, name),
                "--as-of", "2026-12-25"] + (extra or [])
        out = io.StringIO()
        with redirect_stdout(out):
            code = doctor.main(argv)
        return code, out.getvalue()

    def test_clean_example(self):
        code, out = self.run_example("clean.csv")
        self.assertEqual(code, 0)
        self.assertIn("Cards: 10", out)
        self.assertIn("Health score: 100/100", out)
        self.assertIn("Errors: 0  Warnings: 0", out)

    def test_warnings_only_example(self):
        code, out = self.run_example("warnings-only.csv")
        self.assertEqual(code, 0)
        self.assertIn("Cards: 12", out)
        self.assertIn("Errors: 0  Warnings: 15", out)
        self.assertIn("Health score: 75/100", out)

    def test_warnings_only_strict(self):
        code, out = self.run_example("warnings-only.csv",
                                     ["--strict"])
        self.assertEqual(code, 1)

    def test_sample_example(self):
        code, out = self.run_example("sample.csv")
        self.assertEqual(code, 1)
        self.assertIn("Cards: 34", out)
        self.assertIn("Errors: 17  Warnings: 33", out)
        self.assertIn("Health score: 31/100", out)


if __name__ == "__main__":
    unittest.main()
