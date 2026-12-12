"""Read-only supervisor analytics for settled simulation receipts."""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

import streamlit as st

from database import CATALOG

PERIODS = {"7 days": 7, "30 days": 30, "90 days": 90}


def display_tnd(millimes: int) -> str:
    # Reporting totals may exceed the limit for one customer balance.
    whole, fraction = divmod(abs(millimes), 1000)
    sign = "−" if millimes < 0 else ""
    return f"{sign}{whole:,}.{fraction:03d} TND"


def report_period(receipts: list[dict], days: int, today: date) -> dict:
    """Use complete UTC calendar dates through today, including days with zero activity."""
    if days not in PERIODS.values():
        raise ValueError("Unsupported reporting window")
    start = today - timedelta(days=days - 1)
    previous_start = start - timedelta(days=days)
    daily = {(start + timedelta(days=i)).isoformat(): 0 for i in range(days)}
    courses = defaultdict(int)
    current = []
    settled = declined = previous = undated = 0
    for receipt in receipts:
        try:
            stamp = datetime.fromisoformat(receipt["processed_at"])
            if stamp.tzinfo:
                stamp = stamp.astimezone(timezone.utc).replace(tzinfo=None)
            day = stamp.date()
        except (ValueError, TypeError, OverflowError):
            undated += 1
            continue
        successful = receipt["status"] == "SUCCESS"
        amount = receipt["debit_millimes"] if successful else 0
        if previous_start <= day < start:
            previous += amount
        if not start <= day <= today:
            continue
        current.append(
            {**receipt, "processed_at": stamp.isoformat(sep=" ", timespec="seconds")}
        )
        if successful:
            daily[day.isoformat()] += amount
            courses[receipt["offer_id"]] += amount
            settled += 1
        elif receipt["status"] == "DECLINED":
            declined += 1
    return {
        "start": start,
        "through": today,
        "daily": daily,
        "courses": dict(courses),
        "receipts": sorted(current, key=lambda row: row["processed_at"], reverse=True),
        "settled": settled,
        "declined": declined,
        "revenue": sum(daily.values()),
        "previous_revenue": previous,
        "undated": undated,
    }


def receipt_rows(receipts, outcome="All outcomes", query=""):
    needle = query.strip().casefold()
    rows = []
    for receipt in receipts:
        status = "Settled" if receipt["status"] == "SUCCESS" else "Declined"
        if outcome != "All outcomes" and status != outcome:
            continue
        course = CATALOG.get(receipt["offer_id"], {}).get("name", receipt["offer_id"])
        identifiers = (
            receipt["transaction_id"],
            receipt["order_id"],
            receipt["dossier_id"],
            course,
        )
        if not any(needle in value.casefold() for value in identifiers):
            continue
        rows.append(
            {
                "Processed (UTC)": receipt["processed_at"],
                "Course": course,
                "Outcome": status,
                "Debit": display_tnd(receipt["debit_millimes"]),
                "Receipt": receipt["transaction_id"],
            }
        )
    return rows


def show_overview(report: dict):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.title("Payment overview", anchor=False)
        period = st.segmented_control(
            "Reporting period",
            list(PERIODS),
            default="30 days",
            required=True,
            key="period",
            width="content",
        )
    data = report_period(
        report["transactions"], PERIODS[period], datetime.now(timezone.utc).date()
    )
    st.caption(
        f"{data['start']:%d %b %Y} – {data['through']:%d %b %Y}  ·  UTC  ·  Simulated payments"
    )
    volume = data["settled"] + data["declined"]
    previous = data["previous_revenue"]
    diff = data["revenue"] - previous
    with st.container(horizontal=True):
        st.metric(
            "Settled revenue",
            display_tnd(data["revenue"]),
            delta=display_tnd(diff).replace("−", "-") if previous or diff else None,
            height="stretch",
            icon=":material/account_balance_wallet:",
            help=f"Change from the preceding {PERIODS[period]} days.",
            border=True,
        )
        st.metric(
            "Settled payments",
            data["settled"],
            border=True,
            height="stretch",
            icon=":material/check_circle:",
        )
        st.metric(
            "Declined payments",
            data["declined"],
            border=True,
            height="stretch",
            icon=":material/cancel:",
        )
        st.metric(
            "Success rate",
            f"{data['settled'] / volume:.1%}" if volume else "—",
            height="stretch",
            icon=":material/percent:",
            help="Settled receipts divided by all payment attempts in this period.",
            border=True,
        )

    left, right = st.columns([1.65, 1], gap="medium")
    with left.container(border=True, height="stretch"):
        st.subheader("Daily settlements", anchor=False)
        st.caption("Simulated revenue received per day · TND")
        if data["settled"]:
            points = [
                [date.fromisoformat(day).strftime("%d %b"), value / 1000]
                for day, value in data["daily"].items()
            ]
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis", "renderMode": "richText"},
                    "grid": {"left": 18, "right": 25, "top": 16, "bottom": 30},
                    "xAxis": {
                        "type": "category",
                        "boundaryGap": False,
                        "axisLabel": {"hideOverlap": True, "fontSize": 11},
                    },
                    "yAxis": {"type": "value", "splitNumber": 4},
                    "dataset": {"source": [["UTC date", "Settled TND"], *points]},
                    "series": [
                        {
                            "name": "Settled TND",
                            "type": "line",
                            "showSymbol": False,
                            "lineStyle": {"width": 3},
                            "areaStyle": {"opacity": 0.15},
                        }
                    ],
                },
                height=230,
                alt=f"Daily settled revenue totals {display_tnd(data['revenue'])} across this period.",
            )
        else:
            st.info("Settled payments will appear here after a successful simulation.")
    with right.container(border=True, height="stretch"):
        st.subheader("Revenue by course", anchor=False)
        st.caption("Share of settled revenue")
        if data["courses"]:
            for code, amount in sorted(
                data["courses"].items(), key=lambda item: -item[1]
            ):
                course = CATALOG.get(code, {}).get("name", code)
                share = amount / data["revenue"]
                st.progress(share, text=f"{course} · {share:.0%}")
        else:
            st.caption("No course revenue in this period.")

    with st.container(border=True):
        st.subheader("Payment activity", anchor=False)
        with st.container(horizontal=True, vertical_alignment="bottom"):
            query = st.text_input(
                "Find a receipt",
                placeholder="Course, receipt, order or dossier",
                key="receipt_query",
            )
            outcome = st.selectbox(
                "Outcome",
                ["All outcomes", "Settled", "Declined"],
                key="outcome",
                width=180,
            )
        rows = receipt_rows(data["receipts"], outcome, query)
        if rows:
            st.dataframe(
                rows,
                hide_index=True,
                height=210,
                alt="Filtered payment receipts with their debited amounts and outcomes.",
            )
        else:
            st.caption("No receipts match the current period and filters.")
        if data["undated"]:
            st.caption(
                f"{data['undated']} receipts with unavailable dates remain in History."
            )


def objection_topic(text: str) -> str:
    """Summarize model observations without sending free text to the browser."""
    words = text.casefold()
    for topic, terms in (
        ("Cost", ("budget", "price", "cost", "expensive", "afford")),
        ("Availability", ("time", "schedule", "date", "duration")),
        ("Course fit", ("content", "level", "experience", "prerequisite")),
        ("Payment", ("payment", "installment", "refund")),
    ):
        if any(term in words for term in terms):
            return topic
    return "Other"


ALERT_NAMES = {
    "SEC-001": "Prompt injection attempt",
    "SEC-002": "Required step skipped",
    "SEC-003": "Invalid offer",
}


def show_signals(report: dict):
    alerts = Counter(alert["alert_code"] for alert in report["alerts"])
    objections = Counter(
        objection_topic(value) for value in report["metrics"]["collected_objections"]
    )
    left, right = st.columns(2)
    with left.container(border=True):
        st.metric("Security alerts", alerts.total())
        if alerts:
            for code, count in alerts.most_common():
                st.text(f"{ALERT_NAMES.get(code, code)} · {count}")
        else:
            st.caption("No alerts recorded.")
    with right.container(border=True):
        st.metric("Customer objections", objections.total())
        if objections:
            for topic, count in objections.most_common():
                st.text(f"{topic} · {count}")
            st.caption(
                "Topics grouped by keyword from the latest analysis per dossier."
            )
        else:
            st.caption("No objections recorded in the latest customer analyses.")
