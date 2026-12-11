"""Advi-Pay local Streamlit simulation."""

import os
import sqlite3
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from agents.llm_client import llm_available
from agents.strategy_agent import generate_recommendations
from database import CATALOG
from money import format_millimes, format_tnd
from persistence import DATABASE_PATH
from repository import Repository
from workflow import OPEN, TEST_BALANCES, Challenge, Checkout

if os.getenv("PYTHON_DOTENV_DISABLED") != "1":
    load_dotenv(Path(__file__).with_name(".env"))

st.set_page_config(page_title="Advi-Pay | Training checkout", layout="wide")
st.title("Advi-Pay")
st.caption(
    "Training marketplace · Simulated payments in TND · Use fictional details only"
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
    for key in ("access", "supervisor", "challenge", "shown_version", "notice"):
        state.pop(key, None)


def access_screen(checkout: Checkout):
    with st.container(horizontal=True):
        with st.container(border=True, height="stretch"):
            st.subheader("Customer")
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
            st.subheader("Supervisor")
            if not os.getenv("ADVIPAY_SUPERVISOR_PIN"):
                st.info(
                    "Set ADVIPAY_SUPERVISOR_PIN in the local environment and restart to enable reviews."
                )
                return
            challenge = state.setdefault("challenge", Challenge())
            with st.form("verify", clear_on_submit=True, border=False):
                pin = st.text_input("Supervisor PIN", type="password", key="pin")
                answer = st.number_input(
                    f"What is {challenge.left} + {challenge.right}?",
                    step=1,
                    value=0,
                    key="answer",
                )
                if st.form_submit_button("Open dashboard", key="login"):
                    state.pop("challenge", None)
                    try:
                        state.supervisor = challenge.authenticate(pin, answer)
                    except PermissionError:
                        state.notice = "Verification failed. Try the new challenge."
                    st.rerun()


def customer_screen(checkout: Checkout):
    dossier = checkout.customer(state.access)
    status = dossier["dossier_status"]
    version = dossier["version"]
    previous = state.get("shown_version", version)
    state.shown_version = version
    with st.sidebar:
        st.subheader("Your dossier")
        st.caption(dossier["client_id"])
        st.metric("Available balance", format_millimes(dossier["balance_millimes"]))
        budget = dossier["max_budget_millimes"]
        if budget is not None:
            st.metric("Budget", format_millimes(budget))
        st.caption("Groq enabled" if llm_available() else "Offline catalog mode")
        with st.expander("Save recovery code"):
            st.write("Keep this code private. It opens your dossier after a restart.")
            st.code(state.access, language=None)
        st.button("Refresh status", key="refresh")
        st.button("Leave conversation", key="leave", on_click=leave)

    st.subheader(STATUS.get(status, "Dossier closed"))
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
    if not dossier["messages"]:
        st.write("Choose a course below or describe what you want to learn.")
        for code, course in CATALOG.items():
            if st.button(f"{course['name']} · {format_tnd(course['price'])}", key=code):
                checkout.message(state.access, previous, code)
                st.rerun()
    st.caption(
        "Try “Catalog”, “My budget is 3000 TND” or “Quantity: 3”. Group quotes are for preview."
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
        st.markdown(
            f"**{CATALOG[order['offer_id']]['name']}** · {order['status'].title()}"
        )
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
                    "Approve order", key=f"approve_{order_id}", type="primary"
                )
                decline = st.button("Decline order", key=f"decline_{order_id}")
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


def supervisor_screen(checkout: Checkout):
    with st.sidebar:
        st.subheader("Supervisor")
        st.button("Refresh dashboard", key="refresh")
        st.button("Sign out", key="logout", on_click=leave)
    report = checkout.dashboard(state.supervisor)
    metrics = report["metrics"]
    payments = metrics["payments"]
    with st.container(horizontal=True):
        st.metric("Dossiers", metrics["interactions"], border=True)
        st.metric("Pending", payments["pending"], border=True)
        st.metric("Paid", payments["successful"], border=True)
        st.metric("Declined", payments["declined"], border=True)
        st.metric(
            "Simulated revenue", format_tnd(metrics["simulated_revenue"]), border=True
        )
    view = st.segmented_control(
        "Workspace",
        ["Review queue", "Performance", "History"],
        default="Review queue",
        required=True,
        key="view",
    )
    if view == "Review queue":
        pending = [
            o for o in report["orders"] if o["status"] in {"CONFIRMED", "APPROVED"}
        ]
        if not pending:
            st.info("No orders awaiting review or payment.")
        for order in pending:
            review_order(checkout, order)
    elif view == "Performance":
        with st.container(horizontal=True):
            st.metric("Interested prospects", metrics["interested_prospects"])
            st.metric("Paid registrations", metrics["paid_registrations"])
            st.metric("Average order", format_tnd(metrics["average_order_value"]))
        with st.container(horizontal=True):
            for label, key in [
                ("Conversion", "conversion_percent"),
                ("Success rate", "success_percent"),
                ("Decline rate", "decline_percent"),
            ]:
                st.metric(label, f"{metrics[key]:.2f}%")
        st.subheader("Recommendations")
        for item in generate_recommendations(metrics)["recommendations"]:
            with st.container(border=True):
                st.write(item["observation"])
                st.write(item["suggested_action"])
                st.caption(item["tracking_metric"])
    else:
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
except ValueError:
    st.error(
        "Request rejected. Refresh the dossier and check your message for sensitive details."
    )
except (sqlite3.Error, RuntimeError, OSError):
    st.error("Storage unavailable. Check the database and retry the operation.")
