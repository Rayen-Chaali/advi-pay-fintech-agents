from datetime import date

from dashboard import display_tnd, objection_topic, receipt_rows, report_period


def receipt(day, status="SUCCESS", amount=1234, course="FORM-ML"):
    return {
        "processed_at": day,
        "status": status,
        "debit_millimes": amount,
        "offer_id": course,
        "transaction_id": "TX-a",
        "dossier_id": "DOS-b",
        "order_id": "CMD-c",
    }


def test_reporting_window_uses_utc_and_full_previous_period():
    rows = [
        receipt("2026-12-12 15:01:00"),
        receipt("2026-12-06 00:00:00"),
        receipt("2026-12-06T00:12:00+01:00"),
        receipt("2026-11-29"),
        receipt("2026-11-28"),
        receipt("2026-12-13"),
        receipt("unknown"),
        receipt("2026-12-10", "DECLINED", 0),
    ]
    report = report_period(rows, 7, date(2026, 12, 12))
    assert report["revenue"] == 2468
    assert report["previous_revenue"] == 2468
    assert report["courses"] == {"FORM-ML": 2468}
    assert len(report["daily"]) == 7 and report["daily"]["2026-12-11"] == 0
    assert (report["settled"], report["declined"], report["undated"]) == (2, 1, 1)


def test_receipt_search_filters_and_projects_only_public_report_fields():
    records = [
        {**receipt("2026-12-12"), "idempotency_key": "private"},
        receipt("2026-12-12", "DECLINED", 0),
    ]
    rows = receipt_rows(records, "Declined", " machINe ")
    assert len(rows) == 1 and rows[0]["Debit"] == "0.000 TND"
    assert "private" not in str(rows)
    assert receipt_rows(records, "Settled", "cmd-C")[0]["Debit"] == "1.234 TND"
    assert not receipt_rows(records, query="unknown")


def test_report_aggregate_keeps_millime_precision_above_per_account_limit():
    assert display_tnd(10**15 + 1) == "1,000,000,000,000.001 TND"
    assert display_tnd(-1) == "−0.001 TND"


def test_objections_use_fixed_topics():
    assert objection_topic("Price exceeds my budget") == "Cost"
    assert objection_topic("Need to check the schedule") == "Availability"
    assert objection_topic("Anything else from the conversation") == "Other"


def test_receipts_are_sorted_and_displayed_in_utc():
    records = [receipt("2026-12-12T00:15:00+02:00"), receipt("2026-12-11 23:00:00")]
    rows = report_period(records, 7, date(2026, 12, 12))["receipts"]
    assert [row["processed_at"] for row in rows] == [
        "2026-12-11 23:00:00",
        "2026-12-11 22:15:00",
    ]
