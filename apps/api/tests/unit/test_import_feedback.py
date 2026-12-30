"""Feedback that the assessment and invitation importers show people before saving."""

import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from tavan_api.domain import calendar, csvimport
from tavan_api.errors import Problem
from tavan_api.events import catalog
from tavan_api.pagination import decode_cursor, decode_keyset, encode_keyset
from tavan_common.jalali import to_gregorian, to_jalali


def test_mixed_questions_keep_valid_rows_and_pin_errors_to_the_original_csv_line():
    parsed = csvimport.parse_items(
        "\ufefftype,body,correct,option_a,option_b,option_c,skill,tolerance\n"
        'mcq_multi,"Pick the even numbers, in any order.","A,c",4,7,8,math; number,\n'
        "mcq_multi,Choose an answer,d,Five,Six,,,\n"
        "mcq_single,Choose only one,a;b,Fall,Winter,,,\n"
        "numeric,Half a dozen plus one,۷,,,,math,۰.۵\n"
        "short,Name the weekday, Friday ; جمعه ; ,,,,,\n"
        "numeric,Enter a count,not a number,,,,,\n"
    )
    assert not parsed.fatal
    assert [row.row for row in parsed.rows if not row.ok] == [3, 4, 7]
    assert [row.error for row in parsed.rows if not row.ok] == [
        "correct must name existing options (a;c)",
        "a single-answer question has exactly one correct option",
        "correct must be a number",
    ]
    choice, number, short = [row.data for row in parsed.rows if row.ok]
    assert choice and choice["key"] == {"correct": ["a", "c"]}
    assert choice["skill_ids"] == ["math", "number"]
    assert choice["body_md"] == "Pick the even numbers, in any order."
    assert number and number["key"] == {"value": 7, "tolerance": 0.5}
    assert short and short["key"] == {"accepted": ["Friday", "جمعه"]}


def test_import_column_and_row_limits_preserve_the_last_valid_row():
    assert csvimport.parse_items("body\nUnit title").fatal == "missing columns: correct, type"
    assert (
        csvimport.parse_invitations("name\nA").fatal == "the file needs an email or a phone column"
    )
    questions = "type,body,correct\n" + "short,Name a season,Spring\n" * 501
    invites = "email\n" + "".join(f"row-{i}@example.test\n" for i in range(1001))
    for parsed, limit in (
        (csvimport.parse_items(questions), 500),
        (csvimport.parse_invitations(invites), 1000),
    ):
        assert parsed.fatal == f"more than {limit} rows"
        assert len(parsed.rows) == limit
        assert parsed.rows[-1].row == limit + 1
        assert all(row.ok for row in parsed.rows)


def test_invitation_contacts_are_normalized_before_duplicates_are_reported():
    rows = csvimport.parse_invitations(
        "name,phone,email,external_ref\n"
        "Pat,, PAT@example.test , row-42 \n"
        "Pat,,pat@example.test,\n"
        "Cam,+۱۲۰۲۵۵۵۰۱۲۳,,\n"
        "Kim,+1 (202) 555-0123,,\n"
        "Val,+1,,\n"
        "Jo,,jo-at-mail,\n"
        "Unnamed,,,\n"
    ).rows
    assert rows[0].data == {
        "name": "Pat",
        "email": "pat@example.test",
        "phone": None,
        "external_ref": "row-42",
    }
    assert rows[2].data and rows[2].data["phone"] == "+12025550123"
    assert [(r.row, r.error) for r in rows if not r.ok] == [
        (3, "duplicate in this file"),
        (5, "duplicate in this file"),
        (6, "invalid phone number"),
        (7, "invalid email"),
        (8, "no email or phone"),
    ]


@pytest.mark.parametrize(
    "value",
    ["not valid", encode_keyset("2026-01-01", "a"), encode_keyset("1880-01-01T00:00:00Z", "a")],
)
def test_bad_dates_get_a_field_error_before_the_next_page_query(value):
    with pytest.raises(Problem) as exc:
        decode_cursor(value)
    assert (exc.value.status, exc.value.slug) == (400, "invalid-cursor")


def test_order_cursor_keeps_persian_keys_and_rejects_invalid_input():
    assert decode_keyset(encode_keyset("درس", "item-2")) == ("درس", "item-2")
    for value in ("?", encode_keyset("unit", "a\0b")):
        with pytest.raises(Problem) as exc:
            decode_keyset(value)
        assert exc.value.slug == "invalid-cursor"


def test_provisional_calendar_crosses_new_year_without_duplicates():
    start = to_gregorian(1404, 12, 29)
    end = to_gregorian(1405, 1, 3)
    assert calendar.calendar_version(1405).endswith(".p1")
    assert calendar.holiday_dates(start, end) == {
        start,
        end - timedelta(days=2),
        end - timedelta(days=1),
        end,
    }
    assert calendar.holiday_dates(end, start) == set()
    listed = calendar.holidays(1405)
    assert [(h.day, h.name) for h in listed] == sorted({(h.day, h.name) for h in listed})
    assert all(to_jalali(h.day).year == 1405 for h in listed)
    assert calendar.plausible(date(2100, 12, 31))
    assert not calendar.plausible(date(2101, 1, 1))


def test_exported_event_examples_match_the_declared_contract(tmp_path: Path):
    stale = tmp_path / "withdrawn.json"
    stale.write_text("{}")
    notes = tmp_path / "notes.md"
    notes.write_text("Do not replace")
    catalog.main(str(tmp_path))
    assert notes.read_text() == "Do not replace"
    assert {p.stem for p in tmp_path.glob("*.json")} == set(catalog.EVENTS)
    for topic, event in catalog.EVENTS.items():
        spec = json.loads((tmp_path / f"{topic}.json").read_text())
        (sample,) = spec["examples"]
        assert sample["type"] == topic == spec["properties"]["type"]["const"]
        assert spec["properties"]["data"]["additionalProperties"] is False
        assert event.model_validate(sample["data"])
