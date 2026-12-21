"""SOP Feasibility & Complexity Scorer, Agentic TCO & Token Economics Calculator, "Conversational SDD" Interviewer.

Turns Automation Process SOP into Automation Process Insights for delivery and automation managers.
"""
import io
import os

import pandas as pd
import streamlit as st
from pypdf import PdfReader

from agent import run, to_markdown
from demo import SECTIONS
from prompts import SYSTEM_PROMPT

st.set_page_config(page_title="SOP Feasibility & Agentic TCO Scorer", page_icon="🤖", layout="wide")


def setting(name: str, default: str = "") -> str:
    """Read a setting from Streamlit secrets first, then from the environment."""
    try:
        value = st.secrets.get(name, "")
    except Exception:  # no secrets file: perfectly normal in demo mode
        value = ""
    return str(value or os.getenv(name, default)).strip()


API_KEY = setting("AI_API_KEY")
BASE_URL = setting("AI_BASE_URL", "https://api.openai.com/v1")
MODEL = setting("AI_MODEL", "gpt-4o-mini")

STATUS_COLOUR = {"Green": "#16a34a", "Amber": "#d97706", "Red": "#dc2626"}
SECTION_ICON = {"Feasibility": "🎯", "Token Economics": "💰", "Workflow": "⚙️", "Risks": "⚠️", "Blockers": "⛔"}

st.markdown(
    """
    <style>
      .block-container {padding-top: 1.8rem; max-width: 1150px;}
      .hero {background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%); color: #ffffff; padding: 22px 26px;
             border-radius: 14px; margin-bottom: 18px;}
      .hero h1 {font-size: 1.65rem; margin: 0 0 6px 0; color: #ffffff; font-weight: 700;}
      .hero p {margin: 0; opacity: .9; font-size: 0.96rem; color: #e2e8f0;}
      .card {background: #ffffff; color: #0f172a; border: 1px solid #e2e8f0; border-radius: 12px; padding: 16px 18px; margin-bottom: 14px;
             box-shadow: 0 1px 3px rgba(0,0,0,.05);}
      .card h4 {margin: 0 0 10px 0; font-size: 1.05rem; font-weight: 600;}
      .item {padding: 8px 0; border-top: 1px dashed #e2e8f0; font-size: .95rem; line-height: 1.5;}
      .item:first-of-type {border-top: none;}
      .tag {display: inline-block; font-size: .75rem; padding: 2px 8px; border-radius: 999px; background: #eef2ff; color: #3730a3;
            margin-left: 6px; font-weight: 500;}
      .status {display: inline-block; color: #fff; font-weight: 700; padding: 6px 14px; border-radius: 999px; font-size: .95rem;}
      .step {color: #0f172a; padding: 10px 14px; border-left: 4px solid #16a34a; background: #f8fafc; margin-bottom: 10px; border-radius: 6px; font-size: .95rem;}
      .step.bad {border-left-color: #d97706;}
      .footer {text-align: center; color: #64748b; font-size: .85rem; margin-top: 36px; padding-top: 16px; border-top: 1px solid #e2e8f0;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    '<div class="hero"><h1>🤖 SOP Feasibility & Complexity Scorer</h1>'
    "<p>Turns automation process SOPs into feasibility insights, agentic token economics & TCO calculations, "
    "and conversational SDD gap questions.</p></div>",
    unsafe_allow_html=True,
)

st.caption("ℹ️ Enterprise Systems Notice: External enterprise integrations (SAP S/4HANA, ServiceNow, Oracle DB, Jira, and live Token Pricing APIs) use simulated sample data in this environment rather than live connections.")

if API_KEY:
    st.success(f"Using a real AI model ({MODEL}).")
else:
    st.info("Demo mode: no AI key added yet, so the agent uses simple rules. Add your key to use a real model (see the README).")

SAMPLES = {
    "Invoice Processing & Vendor Reconciliation SOP": "sample_updates.txt",
    "AMPNET Maturity: eRollover to SMSF ESA (PDF)": "samples/AMPNET Maturity Full eRollover to SMSF ESA Conventional Super MACRO.pdf",
    "AMPNET Maturity: Member Payment Non-Super SPECTRA (PDF)": "samples/AMPNET Maturity Full Member Payment Conventional Non-Super SPECTRA.pdf",
    "AMPNET Maturity: Member Payment Super MACRO (PDF)": "samples/AMPNET Maturity Full Member Payment Conventional Super MACRO (1).pdf",
    "AMPNET Maturity: Investment Linked Super MACRO (PDF)": "samples/AMPNET Maturity Full Member Payment Investment Linked Super MACRO.pdf",
    "Sample 1: Customer Refund & Chargeback SOP (Normal)": "samples/sample1.txt",
    "Sample 2: Employee HR Onboarding & IT Provisioning (Normal)": "samples/sample2.txt",
    "Sample 3: Purchase Requisition & Coupa-SAP (Messy & Typos)": "samples/sample3.txt",
    "Sample 4: Inventory Discrepancy Reconciliation (Very Short)": "samples/sample4.txt",
    "Sample 5: Healthcare Prior Authorization (Missing Info)": "samples/sample5.txt",
}


def extract_pdf_text(data: bytes) -> str:
    """Extract selectable text from PDF bytes."""
    reader = PdfReader(io.BytesIO(data))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    return "\n\n".join(p for p in pages if p)


@st.cache_data(show_spinner=False)
def read(p: str) -> str:
    try:
        if p.lower().endswith(".pdf"):
            with open(p, "rb") as f:
                return extract_pdf_text(f.read())
        with open(p, encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


if "updates" not in st.session_state:
    st.session_state.updates = ""

left, right = st.columns([1, 1.35], gap="large")

with left:
    pick = st.selectbox("Choose a sample SOP", list(SAMPLES))
    c1, c2 = st.columns(2)
    if c1.button("📋 Load sample SOP", width="stretch"):
        st.session_state.updates = read(SAMPLES[pick])
    up = c2.file_uploader("or upload an SOP file (.pdf, .txt, .md)", type=["pdf", "txt", "md", "csv"], label_visibility="collapsed")
    if up is not None and st.session_state.get("_uploaded") != up.name:
        raw_bytes = up.read()
        if up.name.lower().endswith(".pdf"):
            try:
                extracted = extract_pdf_text(raw_bytes)
            except Exception as err:
                st.error(f"Could not read PDF file: {err}")
                extracted = ""
            if not extracted.strip():
                st.warning("No selectable text found in this PDF. It may be scanned or image-only.")
            st.session_state.updates = extracted
        else:
            st.session_state.updates = raw_bytes.decode("utf-8", errors="ignore")
        st.session_state._uploaded = up.name
    updates = st.text_area(
        "Automation Process Standard Operating Procedure (SOP)",
        key="updates",
        height=330,
        placeholder="Paste your automation SOP steps, systems, transaction volumes, human hours, and exception rules here...",
    )
    go = st.button("Generate Process Insights", type="primary", width="stretch")

with right:
    if go:
        if not updates.strip():
            st.warning("Paste an automation SOP first, or press 'Load sample SOP'.")
        else:
            with st.spinner("Analyzing SOP, scoring feasibility, calculating token TCO, and checking results..."):
                try:
                    result, steps = run(updates, SYSTEM_PROMPT, API_KEY, BASE_URL, MODEL)
                except Exception as err:
                    st.error(f"The AI model could not answer. Check your key and model name, then try again. Details: {err}")
                    st.stop()
            st.session_state.result, st.session_state.steps = result, steps

    result = st.session_state.get("result")
    steps = st.session_state.get("steps", [])
    if not result:
        st.markdown(
            '<div class="card"><h4>How it works</h4>'
            '<div class="item">1. Paste your SOP, or press <b>Load sample SOP</b>.</div>'
            '<div class="item">2. Press <b>Generate Process Insights</b>.</div>'
            '<div class="item">3. The agent scores feasibility, calculates token economics, flags blockers, and produces SDD gap questions.</div></div>',
            unsafe_allow_html=True,
        )
    else:
        items = result.get("items", [])
        count = lambda s: len([i for i in items if i.get("section") == s])
        colour = STATUS_COLOUR.get(result.get("status", ""), "#6b7280")
        st.markdown(
            f'<span class="status" style="background:{colour}">Feasibility Status: {result.get("status", "Not enough information")}</span>'
            f'&nbsp;&nbsp;<span style="color:#475569">{result.get("status_reason", "")}</span>',
            unsafe_allow_html=True,
        )
        st.write("")
        if result.get("headline"):
            st.markdown(
                f'<div class="card" style="border-left:6px solid {colour}"><h4>Key Feasibility & TCO Highlight</h4>'
                f'<div style="font-size:1.08rem">{result["headline"]}</div></div>',
                unsafe_allow_html=True,
            )
        st.markdown(f"**Executive Summary.** {result.get('summary', 'Not enough information.')}")
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Feasibility Points", count("Feasibility"))
        k2.metric("Token Economics", count("Token Economics"))
        k3.metric("Risks & Blockers", count("Risks") + count("Blockers"))
        k4.metric("SDD Questions", len(result.get("questions", [])))

        tab_report, tab_register, tab_actions, tab_email, tab_questions, tab_steps = st.tabs(
            ["Insights Report", "Risks and Blockers", "Actions and Decisions", "Executive Briefing", "Conversational SDD Gaps", "Agent Steps"]
        )
        with tab_report:
            for s in SECTIONS:
                rows = [i for i in items if i.get("section") == s]
                body = "".join(
                    f'<div class="item">{i.get("text", "")}'
                    + (f'<span class="tag">👤 {i["owner"]}</span>' if i.get("owner") else "")
                    + (f'<span class="tag">📅 {i["due"]}</span>' if i.get("due") else "")
                    + "</div>"
                    for i in rows
                ) or '<div class="item">Nothing to report.</div>'
                st.markdown(f'<div class="card"><h4>{SECTION_ICON[s]} {s}</h4>{body}</div>', unsafe_allow_html=True)
        with tab_register:
            reg = [i for i in items if i.get("section") in ("Risks", "Blockers")]
            if reg:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Type": i["section"][:-1] if i["section"].endswith("s") else i["section"],
                                "Impact": i.get("impact") or "Not known",
                                "Owner": i.get("owner") or "Not known",
                                "Timeline/Due": i.get("due") or "Not known",
                                "Item": i.get("text", ""),
                            }
                            for i in reg
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                st.write("No risks or blockers identified in this SOP.")
        with tab_actions:
            st.markdown("**Top Implementation Actions**")
            for n, a in enumerate(result.get("actions", []) or [], 1):
                st.markdown(
                    f'<div class="step"><b>{n}. {a.get("action", "")}</b><br><span style="color:#475569">Owner: {a.get("owner") or "Not known"}'
                    f'  ·  Why: {a.get("why", "")}</span></div>',
                    unsafe_allow_html=True,
                )
            if not result.get("actions"):
                st.write("No specific actions required.")
            st.markdown("**Strategic Architecture Decisions**")
            for dcs in result.get("decisions", []) or ["None required."]:
                st.markdown(f"- {dcs}")
        with tab_email:
            st.text_area("Manager Briefing Draft", result.get("email", "") or "Not enough information.", height=240)
        with tab_questions:
            st.markdown("**Conversational SDD Questions for Process SME / Team:**")
            for q in result.get("questions", []) or ["No missing information identified."]:
                st.markdown(f"- {q}")
        with tab_steps:
            for n, s in enumerate(steps, 1):
                st.markdown(
                    f'<div class="step {"" if s["ok"] else "bad"}"><b>{n}. {s["name"]}</b> {"✓" if s["ok"] else "!"}<br>'
                    f'<span style="color:#475569">{s["detail"]}</span></div>',
                    unsafe_allow_html=True,
                )

        st.warning("⚠️ Always check this report against your source documents before using it: verify all generated facts, numbers, and systems.")
        st.download_button("Download Process Insights Report", to_markdown(result), file_name="automation-process-insights.md", width="stretch")
        st.caption("Review findings with your Solution Architect and Process Owner before finalizing the SDD.")

st.markdown('<div class="footer">Built by Praveenkumar Balaji at Zero to Live, Future Proof India</div>', unsafe_allow_html=True)
