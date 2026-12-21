"""Demo mode: the same agent steps without an AI key, using simple rules.

It sorts each SOP line into feasibility, token economics, workflow, risks, and blockers,
identifies owners and metrics where it can, and lists conversational SDD questions for missing information.
A real AI model (add your key) does this far better.
"""
import re

SECTIONS = ["Feasibility", "Token Economics", "Workflow", "Risks", "Blockers"]

KEYWORDS = {
    "Blockers": ["blocked", "waiting on", "waiting for", "stuck", "cannot", "can't", "pending approval", "no access", "mfa", "otp", "credential", "firewall", "security policy"],
    "Risks": ["risk", "delay", "delayed", "may slip", "might", "could affect", "concern", "worried", "unstructured", "skewed", "handwritten", "error", "variance", "dispute", "hallucination"],
    "Token Economics": ["token", "tco", "cost", "roi", "volume", "hour", "hours", "savings", "prompt", "invoices", "transactions", "dollars", "$", "budget", "pricing"],
    "Feasibility": ["feasible", "complexity", "score", "api", "rule", "deterministic", "agentic", "llm", "ui automation", "sap", "erp", "portal", "match", "ocr", "extract", "reconciliation"],
}

DAY = re.compile(r"^\s*(mon|tue|wed|thu|fri|sat|sun)[a-z]*\s*[:\-]\s*", re.I)
STEP_PREFIX = re.compile(r"^\s*(?:step\s*\d+|[\d\.\-\*•\)]+)\s*[:\-]?\s*", re.I)
PDF_NOISE = re.compile(r"^(?:page\s*\d+(?:\s*of\s*\d+)?|\d+|confidential\s+document.*|standard\s+operational\s+procedure\s*\(sop\)|version\s+control\.?)$", re.I)
NAME_TO = re.compile(r"\b([A-Z][a-z]+) to follow up\b")
NAME_START = re.compile(r"\b(?:Owner|System|Team|Policy)[:\s]+([A-Za-z0-9\/\s\-]+?)(?=[,\.\)]|$)")
DATE = re.compile(r"\b(\d{1,2}\s(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*|Monday|Tuesday|Wednesday|Thursday|Friday|per day|per week|per month|daily|weekly|monthly)\b", re.I)


def _clean(line: str) -> str:
    return STEP_PREFIX.sub("", DAY.sub("", line)).strip()


def _owner(line: str) -> str:
    m = NAME_START.search(line) or NAME_TO.search(line)
    return m.group(1).strip() if m else ""


def demo_analyse(notes: str) -> dict:
    """Return the same structure the AI model returns (see agent.py)."""
    items = []
    seen = set()
    for raw in notes.splitlines():
        line = _clean(raw)
        if not line or len(line) < 12 or PDF_NOISE.match(line):
            continue
        low = line.lower()
        if low in seen:
            continue
        seen.add(low)
        section = "Workflow"
        for name in ("Blockers", "Risks", "Token Economics", "Feasibility"):
            if any(w in low for w in KEYWORDS[name]):
                section = name
                break
        d = DATE.search(line)
        impact = "High" if section == "Blockers" else "Medium" if section == "Risks" else ""
        items.append({"section": section, "text": line, "owner": _owner(line), "due": d.group(1) if d else "", "impact": impact})

    if len(items) > 45:
        priority = [i for i in items if i["section"] != "Workflow"]
        workflow = [i for i in items if i["section"] == "Workflow"]
        items = priority[:30] + workflow[: max(15, 45 - len(priority[:30]))]

    risks = [i for i in items if i["section"] == "Risks"]
    blockers = [i for i in items if i["section"] == "Blockers"]
    status = "Red" if len(blockers) >= 2 else "Amber" if blockers or risks else "Green"
    questions = []
    for i in blockers + risks:
        if not i["owner"]:
            questions.append(f"Who owns this, and by when will it be resolved: \"{i['text']}\"?")
    if not items:
        questions.append("Not enough information: no SOP was provided.")
    def n(k, word):
        return f"{k} {word}" if k == 1 else f"{k} {word}s"

    feas = len([i for i in items if i["section"] == "Feasibility"])
    econ = len([i for i in items if i["section"] == "Token Economics"])
    actions = [{"action": "Resolve: " + i["text"][:75], "owner": i["owner"] or "", "why": i["section"][:-1] if i["section"].endswith("s") else i["section"]} for i in (blockers + risks)[:3]]
    lead = (blockers + risks)[0]["text"] if (blockers or risks) else "SOP workflow ready for agentic architecture design"
    email = ("Hi Manager,\n\nThe automation feasibility assessment for this SOP is " + status + ". Analysis summary: "
             + n(len(items), "SOP item") + " (" + n(feas, "feasibility point") + ", " + n(econ, "token metric") + ", "
             + n(len(risks), "risk") + " and " + n(len(blockers), "blocker") + "). Critical focus area: " + lead + ".\n\nThe complete SDD gap questions and token economics breakdown are attached.")
    return {
        "headline": f"{status}: {lead}.",
        "actions": actions,
        "decisions": ["Determine whether to configure Human-in-the-Loop exception queues for edge cases and skewed documents."],
        "email": email,
        "status": status,
        "status_reason": f"{n(len(blockers), 'blocker')} and {n(len(risks), 'risk')} identified in SOP.",
        "summary": f"{n(len(items), 'insight')} extracted from SOP: {n(feas, 'feasibility point')}, {n(econ, 'token metric')}, {n(len(risks), 'risk')} and {n(len(blockers), 'blocker')}.",
        "items": items,
        "questions": questions[:5] if questions else ["What is the fallback SLA when external ERP system access times out?"],
    }
