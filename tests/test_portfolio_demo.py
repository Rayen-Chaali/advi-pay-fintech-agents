from datetime import datetime, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from dashboard import report_period
from portfolio_demo import seed_demo
from repository import Repository
from workflow import Challenge, Checkout


def test_seeder_preserves_existing_file(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVIPAY_SUPERVISOR_PIN", "demo")
    existing = tmp_path / "portfolio.sqlite3"
    existing.write_bytes(b"existing database sentinel")
    with pytest.raises(FileExistsError):
        seed_demo(tmp_path, "demo")
    assert existing.read_bytes() == b"existing database sentinel"


def test_demo_dashboard_filtering_and_logout(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVIPAY_SUPERVISOR_PIN", "demo")
    path = seed_demo(tmp_path, "demo")
    monkeypatch.setenv("ADVIPAY_DB", str(path))
    service = Checkout(Repository(path))
    challenge = Challenge()
    actor = challenge.authenticate("demo", challenge.code)
    before = service.dashboard(actor)
    today = datetime.now(timezone.utc).date()
    expected = report_period(before["transactions"], 30, today)
    assert expected["settled"] == 21 and expected["declined"] == 2
    assert (
        len([o for o in before["orders"] if o["status"] in {"APPROVED", "CONFIRMED"}])
        == 2
    )

    app = AppTest.from_file(
        str(Path(__file__).parents[1] / "app.py"), default_timeout=20
    ).run()
    assert not app.dataframe and not app.metric
    prompt = app.session_state["challenge"]
    app.text_input(key="pin").set_value("demo")
    app.text_input(key="answer").set_value(prompt.code)
    app.button(key="login").click().run()
    assert not app.exception
    assert len(app.dataframe[0].value) == 23
    assert len(app.echarts_chart) == 1
    app.segmented_control(key="period").set_value("7 days").run()
    assert len(app.dataframe[0].value) == 10
    app.selectbox(key="outcome").select("Declined").run()
    assert list(app.dataframe[0].value["Debit"]) == ["0.000 TND"]
    app.text_input(key="receipt_query").set_value("missing-course").run()
    assert not app.dataframe
    assert not app.exception
    app.button(key="nav_monitoring").click().run()
    assert not app.exception
    metrics = {item.label: item.value for item in app.metric}
    assert metrics["Customer objections"] == "1"
    assert metrics["Interested prospects"] == "1"
    assert metrics["Security alerts"] == "1"
    assert any("Prompt injection attempt" in item.value for item in app.text)
    assert metrics["Pending payments"] == "2"
    assert service.dashboard(actor) == before
    app.button(key="logout").click().run()
    assert not app.metric and not app.dataframe and not app.echarts_chart
