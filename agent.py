"""The agent: plan, draft, check its own work, fix it, and ask about what is missing.

Steps (shown on the screen):
  1. Read the SOP and sort every point into Feasibility, Token Economics, Workflow, Risks, or Blockers.
  2. Check the draft against three checks:
       a) every point is in one of the five sections,
       b) no number, ticket, owner, cost or date appears that is not in the SOP,
       c) when owners or dates are missing for risks and blockers, it asks about them.
  3. If a check fails, send the problem back to the model and fix the draft (once).
  4. Return the insights report, the conversational SDD questions, and the steps it took.
"""
from __future__ import annotations

import json
import re
import time

from demo import SECTIONS, demo_analyse

FORMAT = """
Answer with ONE JSON object and nothing else, in exactly this shape:
{
  "status": "Green" | "Amber" | "Red",
  "status_reason": "one short sentence explaining overall automation feasibility",
  "headline": "one sentence a manager reads first: key feasibility verdict, token TCO highlight, or primary blocker",
  "summary": "two short sentences summarizing automation feasibility, token economics, and readiness for a busy manager",
  "items": [
    {"section": "Feasibility" | "Token Economics" | "Workflow" | "Risks" | "Blockers",
     "text": "the step or insight, cleaned up, keeping names, systems, tokens and numbers exactly",
     "owner": "a system, role or owner name from the SOP, or empty",
     "due": "a timeline, volume or frequency from the SOP, or empty",
     "impact": "High" | "Medium" | "Low" | "" (only for Risks and Blockers: what it does to feasibility, cost or reliability)}
  ],
  "actions": [{"action": "the most important automation implementation action", "owner": "a role or owner from the SOP, or empty", "why": "the risk, blocker or efficiency gain it addresses"}],
  "decisions": ["a strategic decision the manager must make regarding architecture, LLM model choice, or human-in-the-loop"],
  "email": "a briefing email to the manager or sponsor, under 120 words, plain and factual, starting 'Hi,' and ending with no signature",
  "questions": ["conversational SDD interviewer questions to ask the process SME about missing rules, edge cases, and credentials"]
}
Every point must appear in exactly one item. At most 3 actions, most important first.
Connect the findings: if an edge case threatens feasibility or token costs, say so in the headline and impact.
"""

TOKEN = re.compile(r"\b[A-Z]{2,}-\d+\b|\b\d+(?:\.\d+)?\b")


def _json_from(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("The model did not return the report in the expected format.")
    data = json.loads(m.group(0))
    for k in ("items", "questions", "actions", "decisions"):
        data.setdefault(k, [])
    data.setdefault("headline", "")
    data.setdefault("email", "")
    return data


def check(result: dict, notes: str) -> list[str]:
    """The three checks. Returns the problems found (empty list = all good)."""
    problems = []
    low_notes = notes.lower()
    items = result.get("items", [])
    # a) every note in one of the five sections
    bad = [i for i in items if i.get("section") not in SECTIONS]
    if bad or not items:
        problems.append("Check 1: some points are not in one of the five sections." if items else "Check 1: no points were sorted.")
    # b) nothing invented: numbers, tickets, owners and dates must be in the notes
    invented = []
    for i in items:
        for tok in TOKEN.findall(i.get("text", "")):
            if tok.lower() not in low_notes:
                invented.append(tok)
        for field in ("owner", "due"):
            v = (i.get(field) or "").strip()
            if v and v.lower() not in low_notes:
                invented.append(v)
    for a_ in result.get("actions", []):
        v = (a_.get("owner") or "").strip()
        if v and v.lower() not in low_notes:
            invented.append(v)
    for field in ("headline", "summary", "email"):
        for tok in TOKEN.findall(result.get(field, "") or ""):
            if tok.lower() not in low_notes:
                invented.append(tok)
    if invented:
        problems.append("Check 2: these do not appear in the notes: " + ", ".join(sorted(set(invented))[:8]) + ".")
    # c) missing owners for risks and blockers must lead to questions
    open_items = [i for i in items if i.get("section") in ("Risks", "Blockers") and not (i.get("owner") or "").strip()]
    if open_items and not result.get("questions"):
        problems.append("Check 3: risks or blockers have no owner, but no questions were asked about them.")
    return problems


def _ask_model(client, model: str, system: str, user: str) -> str:
    reply = client.chat.completions.create(
        model=model,
        temperature=0.1,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    return reply.choices[0].message.content or ""


def run(notes: str, system_prompt: str, api_key: str = "", base_url: str = "", model: str = "") -> tuple[dict, list[dict]]:
    """Run the agent. Returns (result, steps)."""
    steps: list[dict] = []

    def step(name: str, detail: str, ok: bool = True):
        steps.append({"name": name, "detail": detail, "ok": ok})

    t0 = time.time()
    if not api_key:
        result = demo_analyse(notes)
        step("Read and sorted the SOP", f"{len(result['items'])} SOP points sorted with simple rules (demo mode).")
    else:
        from openai import OpenAI  # imported here so demo mode needs no key and no network

        client = OpenAI(api_key=api_key, base_url=base_url or None)
        system = system_prompt.strip() + "\n\n" + FORMAT
        result = _json_from(_ask_model(client, model, system, notes))
        step("Read and sorted the SOP", f"{len(result['items'])} SOP points analyzed by the AI model in {time.time() - t0:.1f} s.")

    problems = check(result, notes)
    if not problems:
        step("Checked its own work", "All three checks passed: every point classified, nothing invented, missing owners asked about.")
    else:
        step("Checked its own work", " ".join(problems), ok=False)
        if api_key:
            fix_user = (notes + "\n\nYour previous answer:\n" + json.dumps(result) +
                        "\n\nIt failed these checks:\n- " + "\n- ".join(problems) +
                        "\n\nFix only these problems and answer again in the same JSON shape.")
            result = _json_from(_ask_model(client, model, system, fix_user))
            again = check(result, notes)
            step("Fixed the problems", "All checks pass now." if not again else "Still open: " + " ".join(again), ok=not again)
        else:
            step("Flagged the problems", "In demo mode the agent flags the problems instead of fixing them.", ok=False)

    q = len(result.get("questions", []))
    step("Generated Conversational SDD questions", f"{q} question(s) about missing edge cases and rules." if q else "No information is missing.")
    return result, steps


def to_markdown(result: dict) -> str:
    """The report as plain text, for download or copy."""
    out = [f"# Automation Process Insights: {result.get('status', '')}", "", result.get("headline", ""), "", result.get("summary", ""), ""]
    for s in SECTIONS:
        out.append(f"## {s}")
        rows = [i for i in result.get("items", []) if i.get("section") == s]
        if not rows:
            out.append("- Nothing to report.")
        for i in rows:
            extra = ", ".join(x for x in [f"owner: {i['owner']}" if i.get("owner") else "", f"due: {i['due']}" if i.get("due") else ""] if x)
            out.append(f"- {i.get('text', '')}" + (f" ({extra})" if extra else ""))
        out.append("")
    if result.get("actions"):
        out.append("## Key Implementation Actions")
        out.extend(f"- {x.get('action', '')} (owner: {x.get('owner') or 'not known'})" for x in result["actions"])
        out.append("")
    if result.get("email"):
        out += ["## Executive Briefing Email", result["email"], ""]
    if result.get("questions"):
        out.append("## Conversational SDD Questions")
        out.extend(f"- {q}" for q in result["questions"])
    return "\n".join(out)
