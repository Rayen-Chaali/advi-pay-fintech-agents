"""Advi-Pay local Streamlit simulation."""

import os
import sqlite3
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from agents.llm_client import llm_available
from agents.strategy_agent import generate_recommendations
from course_guidance import previous_options
from dashboard import show_overview, show_signals
from database import CATALOG
from money import format_millimes, format_tnd
from orchestrator import eligible_catalog
from persistence import DATABASE_PATH
from repository import Repository
from verification import LoginAttempts, configured, render_code
from workflow import OPEN, TEST_BALANCES, Challenge, Checkout

if os.getenv("PYTHON_DOTENV_DISABLED") != "1":
    load_dotenv(Path(__file__).with_name(".env"))

LOGO = Path(__file__).with_name("assets") / "advi-pay.svg"
st.set_page_config(
    page_title="Advi-Pay | Payment workspace", page_icon=LOGO, layout="wide"
)
state = st.session_state

STATUS = {
    "NEW": "Choose a course",
    "AWAITING_CUSTOMER_CONFIRMATION": "Review your selection",
    "AWAITING_HUMAN_APPROVAL": "Awaiting supervisor approval",
    "APPROVED": "Approved · Payment pending",
    "PAYMENT_SUCCEEDED": "Simulated payment successful",
    "PAYMENT_DECLINED": "Payment declined · Insufficient funds",
    "SUPERVISOR_DECLINED": "Supervisor declined the order",
    "SECURITY_BLOCKED": "Security check blocked this conversation",
}


def leave():
    for key in (
        "access",
        "supervisor",
        "challenge",
        "challenge_image",
        "shown_version",
        "notice",
        "show_code",
        "view",
        "period",
        "outcome",
        "receipt_query",
    ):
        state.pop(key, None)


def brand(*, compact=False):
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.image(LOGO, width=38 if compact else 54)
        if compact:
            st.header("Advi-Pay", anchor=False)
        else:
            st.title("Advi-Pay", anchor=False)


def turnstile_token(nonce):
    widget = st.components.v2.component(
        "advi_pay_verification",
        html='<div class="verification-widget"></div>',
        js=LOGO.with_name("turnstile.js").read_text(encoding="utf-8"),
        isolate_styles=False,
    )
    result = widget(
        key=f"turnstile_{nonce}",
        data={"sitekey": os.environ["TURNSTILE_SITE_KEY"], "nonce": nonce},
        default={"token": ""},
        on_token_change=lambda: None,
    )
    return result.token


def access_screen(checkout: Checkout):
    brand()
    st.caption("Training marketplace · Simulated payments in Tunisian dinars")
    with st.container(horizontal=True):
        with st.container(border=True, height="stretch"):
            st.subheader("Customer checkout", icon=":material/school:")
            st.write("Explore courses, set a budget and request a quote.")
            balance = None
            if os.getenv("ADVIPAY_MODE_TEST", "false").lower() == "true":
                balance = st.selectbox(
                    "Test opening balance", TEST_BALANCES, format_func=format_tnd
                )
            if st.button("Start a conversation", key="start", type="primary"):
                state.access = checkout.start(balance)
                st.rerun()
            with st.form("resume", clear_on_submit=True, border=False):
                code = st.text_input(
                    "Private recovery code", type="password", key="recovery"
                )
                if st.form_submit_button("Resume conversation", key="restore"):
                    checkout.customer(code.strip())
                    state.access = code.strip()
                    st.rerun()

        with st.container(border=True, height="stretch"):
            st.subheader("Supervisor access", icon=":material/admin_panel_settings:")
            if not os.getenv("ADVIPAY_SUPERVISOR_PIN"):
                st.info(
                    "Set ADVIPAY_SUPERVISOR_PIN in the local environment and restart to enable reviews."
                )
                return
            if not configured():
                st.error(
                    "Supervisor verification is unavailable. Check the verification settings."
                )
                return
            attempts = state.setdefault("login_attempts", LoginAttempts())
            if attempts.blocked():
                st.warning(
                    "Too many unsuccessful attempts. Wait 30 seconds before retrying."
                )
                st.button("Try again", key="retry_login")
                return
            if "challenge" not in state:
                state.challenge = Challenge()
                if state.challenge.mode == "offline":
                    state.challenge_image = render_code(state.challenge.code)
            challenge = state.challenge
            online = challenge.mode == "turnstile"
            answer = turnstile_token(challenge.nonce) if online else ""
            with st.form("verify", clear_on_submit=True, border=False):
                pin = st.text_input("Supervisor PIN", type="password", key="pin")
                if not online:
                    st.image(state.challenge_image, width=300)
                    answer = st.text_input(
                        "Enter the six characters shown above",
                        max_chars=6,
                        key="answer",
                        help="Case-insensitive. Each image expires after two minutes.",
                    )
                with st.container(horizontal=True):
                    login = st.form_submit_button(
                        "Open dashboard",
                        key="login",
                        type="primary",
                        disabled=online and not answer,
                    )
                    refresh = st.form_submit_button(
                        "Retry verification" if online else "New image",
                        key="new_image",
                        icon=":material/refresh:",
                    )
                if login or refresh:
                    state.pop("challenge", None)
                    state.pop("challenge_image", None)
                    if login:
                        try:
                            state.supervisor = challenge.authenticate(pin, answer)
                            state.pop("login_attempts", None)
                        except PermissionError:
                            attempts.failed()
                            state.notice = (
                                "Verification failed or expired. Please try again."
                            )
                    st.rerun()


def customer_screen(checkout: Checkout):
    dossier = checkout.customer(state.access)
    status = dossier["dossier_status"]
    version = dossier["version"]
    previous = state.get("shown_version", version)
    state.shown_version = version
    with st.sidebar:
        brand(compact=True)
        st.caption("Customer workspace")
        st.caption(f"Customer reference · {dossier['client_id'][-8:]}")
        st.metric("Available balance", format_millimes(dossier["balance_millimes"]))
        budget = dossier["max_budget_millimes"]
        if budget is not None:
            st.metric("Budget", format_millimes(budget))
        st.caption("Groq enabled" if llm_available() else "Offline catalog mode")
        if st.toggle("Reveal recovery code", key="show_code"):
            st.write("Keep this code private. It opens your dossier after a restart.")
            st.code(state.access, language=None)
        st.button("Refresh status", key="refresh")
        st.button("Leave conversation", key="leave", on_click=leave)

    st.title("Training checkout", anchor=False)
    choosing = status in OPEN and not dossier.get("presented_quote")
    st.subheader(
        "Choose a course" if choosing else STATUS.get(status, "Dossier closed")
    )
    stages = {
        "NEW": 1,
        "AWAITING_CUSTOMER_CONFIRMATION": 2,
        "AWAITING_HUMAN_APPROVAL": 3,
        "APPROVED": 3,
        "PAYMENT_SUCCEEDED": 4,
        "PAYMENT_DECLINED": 4,
        "SUPERVISOR_DECLINED": 4,
    }
    if status in stages:
        step = 1 if choosing else stages[status]
        st.progress(
            step / 4,
            text=f"Step {step} of 4 · "
            + ("Choose a course", "Review quote", "Supervisor review", "Outcome")[
                step - 1
            ],
        )
    if status == "SECURITY_BLOCKED":
        st.error("The request was blocked. Start a new conversation to continue.")
        return
    for turn in dossier["messages"]:
        with st.chat_message("user"):
            st.text(turn["customer_text"])
        with st.chat_message("assistant"):
            st.markdown(turn["reply"])

    quote = dossier.get("presented_quote")
    if quote:
        with st.container(border=True):
            st.markdown(f"**{CATALOG[quote['offer_id']]['name']}**")
            st.write(
                f"{quote['quantity']} × {format_tnd(quote['unit_price_tnd'])} = {format_tnd(quote['total_tnd'])}"
            )
            if status in OPEN and quote["quantity"] == 1:
                if st.button(
                    "I confirm the order", key=f"confirm_{version}", type="primary"
                ):
                    checkout.confirm(state.access, previous, "I confirm the order")
                    st.rerun()
    if status not in OPEN:
        return
    offers = eligible_catalog(dossier)
    options = previous_options(dossier, offers)
    if not dossier["messages"]:
        with st.chat_message("assistant"):
            st.write(
                "What would you like to learn? Tell me a goal, a total budget or how many people you're training."
            )
    if options:
        with st.container(horizontal=True):
            for code in options:
                if st.button(
                    f"Quote {offers[code]['name']}", key=f"option_{version}_{code}"
                ):
                    checkout.message(state.access, previous, code)
                    st.rerun()
    if quote:
        prompts = ["Tell me more", "Anything cheaper?", "What happens next?"]
    elif plan := dossier["agent_results"].get("Voice_Sales", {}).get("team_plan"):
        prompts = (
            ["One registration per course", "Show team costs", "Compare prices"]
            if plan.get("review")
            else [
                "Review team plan",
                "We’re building a chatbot",
                "We’re working on image recognition",
                "Show team costs",
            ]
        )
        if plan.get("ceiling") is not None:
            prompts.insert(0, "Use the extended budget")
        if dossier["quantity"] > 1:
            prompts = ["One registration per course", "Show team costs"]
    elif dossier.get("original_message") == "Help me choose":
        prompts = [
            "I want to build a chatbot",
            "I want to learn forecasting",
            "I want to learn cybersecurity",
        ]
    elif options:
        prompts = ["Which one is cheaper?", "Compare them", "Help me choose"]
    else:
        prompts = ["Help me choose", "Compare prices", "What fits my budget?"]
    if not offers and not dossier["agent_results"].get("Voice_Sales", {}).get(
        "team_plan"
    ):
        prompts = []
    with st.container(horizontal=True):
        for prompt in prompts:
            if st.button(
                prompt,
                key=f"ask_{version}_{prompt}",
                type="tertiary",
                icon=":material/chat_bubble_outline:",
            ):
                checkout.message(state.access, previous, prompt)
                st.rerun()
    with st.expander("Course catalog", expanded=not dossier["messages"]):
        courses = list(offers.items())
        if not courses:
            st.caption("Check the budget and quantity above to see available courses.")
        for offset in range(0, len(courses), 3):
            for column, (code, course) in zip(
                st.columns(3), courses[offset : offset + 3]
            ):
                with column.container(border=True):
                    st.caption(code)
                    st.markdown(f"**{course['name']}**")
                    st.write(format_tnd(course["total_amount"]))
                    if course["quantity"] > 1:
                        st.caption(f"Total for {course['quantity']} registrations")
                    if st.button(
                        "Get quote", key=code, icon=":material/arrow_forward:"
                    ):
                        checkout.message(state.access, previous, code)
                        st.rerun()
    st.caption(
        "Try “I want to build a chatbot” or “3 seats”. Group quotes are previews."
    )
    if message := st.chat_input(
        "Ask about courses, budget or quantity",
        key="chat",
        max_chars=2000,
        submit_mode="disable",
    ):
        with st.spinner("Checking your request"):
            checkout.message(state.access, previous, message)
        st.rerun()


def review_order(checkout: Checkout, order: dict):
    order_id = order["order_id"]
    total = order["total_millimes"]
    balance = order["balance_millimes"]
    with st.container(border=True):
        course = CATALOG.get(order["offer_id"])
        if course is None:
            st.warning("This historical order refers to an unavailable course.")
            return
        st.caption(order["status"].title())
        st.subheader(course["name"], anchor=False)
        st.caption(f"{order['client_id']} · {order_id}")
        st.write(
            f"{order['quantity']} × {format_millimes(order['unit_price_millimes'])} = {format_millimes(total)}"
        )
        st.write(f"Balance {format_millimes(balance)}")
        if order["max_budget_millimes"] is not None:
            st.write(f"Budget {format_millimes(order['max_budget_millimes'])}")
        if balance < total:
            st.warning("Insufficient funds. Payment will be declined.")
        else:
            st.write(
                f"Balance after simulated payment {format_millimes(balance - total)}"
            )
        if order["status"] == "CONFIRMED":
            with st.container(horizontal=True):
                approve = st.button(
                    "Approve order",
                    key=f"approve_{order_id}_{order['version']}",
                    type="primary",
                )
                decline = st.button(
                    "Decline order", key=f"decline_{order_id}_{order['version']}"
                )
            if approve or decline:
                checkout.review(
                    state.supervisor,
                    order_id,
                    order["version"],
                    approve and not decline,
                )
                st.rerun()
        elif st.button("Simulate payment", key=f"pay_{order_id}", type="primary"):
            receipt = checkout.pay(state.supervisor, order_id, f"checkout-{order_id}")
            state.notice = (
                f"Payment {receipt['status'].lower()} · {receipt['transaction_id']}"
            )
            st.rerun()


def select_view(label: str):
    state.view = label


def supervisor_screen(checkout: Checkout):
    # Authorize before rendering any report or privileged navigation.
    report = checkout.dashboard(state.supervisor)
    metrics = report["metrics"]
    payments = metrics["payments"]
    with st.sidebar:
        brand(compact=True)
        st.caption("Supervisor workspace")
        pending_count = sum(
            order["status"] in {"CONFIRMED", "APPROVED"} for order in report["orders"]
        )
        if pending_count:
            st.badge(
                f"{pending_count} awaiting action",
                icon=":material/pending_actions:",
                color="orange",
            )
        view = state.setdefault("view", "Overview")
        for label, icon in (
            ("Overview", "space_dashboard"),
            ("Review queue", "fact_check"),
            ("Performance", "monitoring"),
            ("History", "history"),
        ):
            st.button(
                label,
                icon=f":material/{icon}:",
                key=f"nav_{icon}",
                width="stretch",
                type="primary" if label == view else "secondary",
                on_click=select_view,
                args=(label,),
            )
        st.divider()
        st.button(
            "Refresh dashboard",
            key="refresh",
            icon=":material/refresh:",
            type="tertiary",
        )
        st.button(
            "Sign out",
            key="logout",
            on_click=leave,
            icon=":material/logout:",
            type="tertiary",
        )
        st.caption("Local simulation · TND")
    if view == "Overview":
        show_overview(report)
    elif view == "Review queue":
        st.title("Review queue", anchor=False)
        st.caption(
            "Confirmed orders require a supervisor decision. Approved orders are ready for simulated payment."
        )
        pending = [
            o for o in report["orders"] if o["status"] in {"CONFIRMED", "APPROVED"}
        ]
        if not pending:
            st.info("No orders awaiting review or payment.")
        for order in pending:
            review_order(checkout, order)
    elif view == "Performance":
        st.title("Portfolio performance", anchor=False)
        st.caption("Lifetime activity across simulated customer dossiers")
        with st.container(horizontal=True):
            st.metric(
                "Customer interactions",
                metrics["interactions"],
                border=True,
                help="One interaction per customer dossier.",
            )
            st.metric("Pending payments", payments["pending"], border=True)
            st.metric("Paid registrations", metrics["paid_registrations"], border=True)
        with st.container(horizontal=True):
            st.metric("Interested prospects", metrics["interested_prospects"])
            st.metric("Average order", format_tnd(metrics["average_order_value"]))
            st.metric("Supervisor declines", metrics["supervisor_declines"])
        with st.container(horizontal=True):
            for label, key in [
                ("Conversion", "conversion_percent"),
                ("Success rate", "success_percent"),
                ("Decline rate", "decline_percent"),
            ]:
                st.metric(label, f"{metrics[key]:.2f}%")
        show_signals(report)
        st.subheader("Strategy recommendations", anchor=False)
        for item in generate_recommendations(metrics)["recommendations"]:
            with st.container(border=True):
                st.write(item["observation"])
                st.write(item["suggested_action"])
                st.caption(item["tracking_metric"])
    else:
        st.title("History", anchor=False)
        st.caption("Lifetime records · All timestamps in UTC")
        for key, label in [
            ("customers", "Customer dossiers"),
            ("orders", "Order history"),
            ("transactions", "Simulated transactions"),
            ("alerts", "Security alerts"),
            ("events", "Audit events"),
        ]:
            st.subheader(label)
            if report[key]:
                st.dataframe(
                    report[key],
                    hide_index=True,
                    alt=f"{label} across all simulated customers",
                )
            else:
                st.caption("No records yet.")


try:
    service = Checkout(Repository(os.getenv("ADVIPAY_DB") or DATABASE_PATH))
    if notice := state.pop("notice", None):
        st.info(notice)
    if "supervisor" in state:
        supervisor_screen(service)
    elif "access" in state:
        customer_screen(service)
    else:
        access_screen(service)
except PermissionError:
    leave()
    st.error("Access denied. Check your credentials.")
    st.button("Return to sign in", key="return_to_sign_in")
except ValueError:
    st.error(
        "Request rejected. Refresh the dossier and check your message for sensitive details."
    )
except (sqlite3.Error, RuntimeError, OSError):
    st.error("Storage unavailable. Check the database and retry the operation.")
