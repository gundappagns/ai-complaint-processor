"""Offline rule-based stand-in for an LLM.

IMPORTANT: this is NOT a language model. It uses regular expressions and
templates so the whole pipeline (ingestion -> extraction -> email + summary ->
reports) can be run and evaluated without an API key. Quality is lower than a
real LLM; use OpenAI or Gemini for real results.
"""

from __future__ import annotations

import json
import re

from .base import LLMClient

LABEL_RE = re.compile(r"^\s*([A-Za-z][A-Za-z /&()'-]{1,40}):\s*(.*)$")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s-]?)?\(?\d{3,5}\)?[\s-]?\d{3,5}(?:[\s-]?\d{3,5})?")
SIGNOFF_RE = re.compile(
    r"(?:Regards|Sincerely|Thanks|Thank you|Best regards|Kind regards|Yours (?:sincerely|faithfully)),?\s*\n\s*"
    r"([A-Z][A-Za-z.'-]+(?: [A-Z][A-Za-z.'-]+){0,3})"
)
NULL_VALUES = re.compile(r"^(none|n/?a|nil|not yet|pending|no resolution|-)\b", re.I)

CATEGORY_KEYWORDS = {
    "Billing": ["charge", "invoice", "billing", "bill ", "overcharg", "double", "payment"],
    "Refund": ["refund", "reimburs", "money back"],
    "Product Defect": ["defect", "broken", "damaged", "faulty", "malfunction", "stopped working", "cracked"],
    "Delivery": ["deliver", "shipment", "courier", "tracking", "parcel", "dispatch"],
    "Service Quality": ["rude", "staff", "agent", "waiting", "behaviour", "behavior", "unprofessional"],
    "Technical Issue": ["app ", "login", "log in", "password", "crash", "error", "otp", "website", "software"],
}
NEGATIVE = [
    "complain", "unhappy", "disappoint", "not working", "defect", "broken", "damaged", "overcharg", "double",
    "delay", "refund", "rude", "unacceptable", "faulty", "problem", "issue", "failed", "unable", "poor",
    "crash", "error", "deducted", "unpaid", "escalat", "waiting", "hung up", "impolite", "cracked",
    "not received", "never arrived", "malfunction", "overheat", "wrong address",
]
POSITIVE = ["thank", "excellent", "appreciate", "great service", "wonderful", "compliment", "happy with"]


SIGNOFF_LINE_RE = re.compile(r"^\s*(thanks|thank you|regards|best regards|kind regards|sincerely)[,!. ]*$", re.I | re.M)


def _between(text: str, tag: str) -> str:
    match = re.search(rf"<{tag}>\n?(.*?)\n?</{tag}>", text, re.S)
    return match.group(1) if match else text


def _labelled(text: str, names: set[str]) -> str | None:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        match = LABEL_RE.match(line)
        if match and match.group(1).strip().lower() in names:
            parts = [match.group(2).strip()]
            for nxt in lines[i + 1 :]:
                if not nxt.strip() or LABEL_RE.match(nxt):
                    break
                parts.append(nxt.strip())
            value = " ".join(p for p in parts if p).strip()
            return value or None
    return None


def _sentences(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text)
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", flat) if s.strip()]


def _count(text: str, words: list[str]) -> int:
    """Count keyword hits. Words are prefix matches; a trailing space means exact word."""
    lowered = text.lower()
    total = 0
    for word in words:
        pattern = rf"\b{re.escape(word.strip())}" + (r"\b" if word.endswith(" ") else "")
        total += len(re.findall(pattern, lowered))
    return total


class MockClient(LLMClient):
    name = "mock"

    def __init__(self, company_name: str = "Acme Customer Care", **kwargs):
        super().__init__(**kwargs)
        self._company = company_name

    # ------------------------------------------------------------------ dispatch
    def _complete(self, *, task: str, system: str, user: str, json_mode: bool) -> str:
        if task == "extraction":
            return json.dumps(self._extract(_between(user, "document")))
        data = json.loads(_between(user, "extracted_data"))
        if task == "email":
            return json.dumps(self._email(data))
        if task == "summary":
            return json.dumps(self._summary(data))
        raise ValueError(f"Unknown task: {task}")

    # ---------------------------------------------------------------- extraction
    def _extract(self, text: str) -> dict:
        body = SIGNOFF_LINE_RE.sub("", text)  # a closing "Thanks," is not praise
        neg, pos = _count(body, NEGATIVE), _count(body, POSITIVE)
        is_complaint = neg >= 1 and not (pos >= 1 and neg <= 1)

        issue = _labelled(text, {"issue", "issue details", "complaint", "complaint description", "problem"})
        if not issue:
            sents = _sentences(text)
            picked = [s for s in sents if _count(s, NEGATIVE) > 0 and not s.lower().startswith(("dear", "update from"))][:2]
            issue = " ".join(picked) or " ".join(sents[1:3]) or "Not specified"

        # Classify from the issue text only, so resolution/attachment wording cannot skew the category.
        scores = {cat: _count(issue, kws) for cat, kws in CATEGORY_KEYWORDS.items()}
        best = max(scores, key=scores.get)
        category = best if scores[best] > 0 else "Other"
        if not is_complaint:
            category = "Other"
            issue = "No complaint raised; the customer shared positive feedback."

        resolution = _labelled(text, {"resolution", "resolution provided", "action taken", "resolution status"})
        if resolution and NULL_VALUES.match(resolution):
            resolution = None
        if not resolution:
            hits = [s for s in _sentences(text) if not re.search(r"\b(nothing|not|never|no|yet|haven't|hasn't)\b", s, re.I) and re.search(
                r"(we have|has been|have been|was|were|is) (refund|replac|credit|resolved|reset|fixed|reversed)"
                r"|case is resolved|under investigation|being processed|in progress", s, re.I)]
            resolution = " ".join(hits[:2]) or None

        esc_value = _labelled(text, {"escalation", "escalation required", "escalation information", "escalated"})
        if esc_value is not None:
            escalated = not NULL_VALUES.match(esc_value) and not re.match(r"no\b|not\b", esc_value, re.I)
        else:
            escalated = bool(re.search(r"escalat", text, re.I)) and not re.search(
                r"no escalation|not (been )?escalated|not require", text, re.I)

        support_value = _labelled(text, {"supporting information", "supporting documents", "attachments", "supporting"})
        if support_value is not None:
            has_support = not NULL_VALUES.match(support_value) and not re.match(r"no\b|not\b", support_value, re.I)
        else:
            has_support = bool(re.search(r"attach|enclosed|screenshot|receipt|invoice copy", text, re.I)) \
                and not re.search(r"no (supporting|attachment)|not attached", text, re.I)

        lowered = text.lower()
        if not is_complaint:
            status = "No Action Required"
        elif escalated:
            status = "Escalated"
        elif resolution and re.search(r"resolved|fixed|reset|refund(ed)? (has been )?(processed|issued)|(has been|was|were) credited|replaced|reversed", resolution):
            status = "Resolved"
        elif re.search(r"in progress|under investigation|being processed|investigating", lowered):
            status = "In Progress"
        else:
            status = "Open"

        name = _labelled(text, {"customer name", "name", "customer", "complainant"})
        if not name:
            sign = SIGNOFF_RE.search(text)
            name = sign.group(1) if sign else None

        email_match = _labelled(text, {"email", "email address", "contact email"}) or ""
        email = (EMAIL_RE.search(email_match) or EMAIL_RE.search(text))
        phone = None
        labelled_phone = _labelled(text, {"phone", "phone number", "contact number", "mobile", "contact"})
        for candidate in [labelled_phone or ""] + [m.group(0) for m in PHONE_RE.finditer(text)]:
            found = PHONE_RE.search(candidate)
            if found and 10 <= len(re.sub(r"\D", "", found.group(0))) <= 13:
                phone = found.group(0).strip()
                break

        return {
            "customer_name": name,
            "email": email.group(0) if email else None,
            "phone": phone,
            "complaint_category": category,
            "issue_description": issue,
            "resolution_provided": resolution,
            "is_complaint": is_complaint,
            "escalation_required": escalated,
            "supporting_document_available": has_support,
            "case_status": status,
        }

    # ------------------------------------------------------------- email/summary
    def _email(self, d: dict) -> dict:
        name = d.get("customer_name") or "Customer"
        category = d["complaint_category"]
        lines = [
            f"Dear {name},",
            "",
            f"Thank you for contacting us and for bringing this matter to our attention. "
            f"We are sorry for the inconvenience you experienced.",
            "",
            f"Our records show that your concern relates to: {d['issue_description']}",
            "",
        ]
        if d.get("resolution_provided"):
            lines.append(f"What we have done so far: {d['resolution_provided']}")
        else:
            lines.append("We have not yet recorded a resolution, and our team is reviewing your case.")
        if d["escalation_required"]:
            lines.append("Your case has been escalated to a senior team member for further attention.")
        lines.append(f"The current status of your case is: {d['case_status']}.")
        lines += ["", "If you have any further questions, please reply to this email.", "",
                  "Kind regards,", "Customer Care Team", self._company]
        return {"subject": f"Update on your {category.lower()} complaint", "body": "\n".join(lines)}

    def _summary(self, d: dict) -> dict:
        who = d.get("customer_name") or "An unidentified customer"
        if not d["is_complaint"]:
            return {
                "case_overview": f"{who} submitted feedback that is not a complaint.",
                "key_issue": "None - positive feedback / no issue raised.",
                "action_taken": "No action was required.",
                "current_status": d["case_status"],
                "recommended_next_action": "Share the feedback with the relevant team; no case follow-up needed.",
            }
        next_action = {
            "Resolved": "Confirm customer satisfaction and close the case.",
            "Escalated": "Follow up with the escalation owner and update the customer.",
            "In Progress": "Track progress to completion and keep the customer informed.",
            "Open": "Assign a case owner and acknowledge the complaint to the customer.",
        }.get(d["case_status"], "Review the case manually.")
        return {
            "case_overview": f"{who} raised a {d['complaint_category'].lower()} complaint.",
            "key_issue": d["issue_description"],
            "action_taken": d.get("resolution_provided") or "No action recorded in the source document.",
            "current_status": d["case_status"],
            "recommended_next_action": next_action,
        }
