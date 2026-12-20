"""Generate N fictional complaint documents plus a ground-truth CSV for evaluation.

Run:  python scripts/generate_bulk_data.py --count 1000 --out data --seed 42
Everything is fictional (names, example.com emails, 555-style numbers).
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

FIRST = ["Aarav", "Priya", "Rahul", "Anita", "Vikram", "Sara", "Meera", "Arjun", "Neha", "Karan", "Divya", "Rohan",
         "Isha", "Aditya", "Kavya", "Manish", "Pooja", "Sanjay", "Tanvi", "Imran", "Lakshmi", "Faisal", "Ananya",
         "John", "Emily", "Daniel", "Olivia", "Michael", "Sophia", "David", "Grace", "Ethan", "Chloe", "Liam"]
LAST = ["Sharma", "Mehta", "Desai", "Nair", "Thomas", "Iyer", "Kapoor", "Singh", "Reddy", "Patel", "Gupta", "Joshi",
        "Khan", "Das", "Menon", "Bose", "Rao", "Verma", "Smith", "Johnson", "Brown", "Taylor", "Wilson", "Clark"]
PRODUCTS = {
    "Billing": ["Premium Internet Plan", "Mobile Postpaid Plan", "Cloud Storage Subscription", "Streaming Subscription"],
    "Refund": ["Wireless Headphones", "Smart Watch", "Running Shoes", "Office Chair"],
    "Product Defect": ["SmartBlend Mixer X200", "AirCool Fan 5", "Laptop Model L14", "Electric Kettle K2"],
    "Delivery": ["Online Order (Laptop Bag)", "Online Order (Sofa Set)", "Online Order (Books)", "Online Order (Phone Case)"],
    "Service Quality": ["Broadband Helpline", "Store Visit", "Installation Service", "Customer Support Chat"],
    "Technical Issue": ["MyBank Mobile App", "Shopping Website", "Smart TV Software", "Photo Editing App"],
}
ISSUES = {
    "Billing": [
        "I was charged twice for my monthly invoice. The amount was debited two times from my card.",
        "My latest bill shows an overcharge of several hundred rupees that I never agreed to.",
        "An incorrect charge appeared on my invoice after I cancelled the plan.",
        "The payment was deducted but my invoice still shows as unpaid.",
    ],
    "Refund": [
        "I returned the item two weeks ago and I was promised a refund within 7 days but I have not received any refund.",
        "My refund request was approved but the money has not reached my account yet.",
        "I want my money back because the product was not as described and the refund keeps getting delayed.",
        "I cancelled my order and was told a refund would be issued, but nothing has been credited.",
    ],
    "Product Defect": [
        "The product stopped working after only a few days of use and the part looks faulty.",
        "The item arrived with a cracked body and does not switch on. It is clearly defective.",
        "The device keeps malfunctioning and overheats, this is a broken unit.",
        "The product is damaged and the motor makes a burning smell.",
    ],
    "Delivery": [
        "My shipment was supposed to be delivered last week but the courier tracking shows no updates.",
        "The parcel has been delayed for many days and nobody can tell me where it is.",
        "My delivery was marked as dispatched but it never arrived at my address.",
        "The courier left the shipment at the wrong address and it is delayed again.",
    ],
    "Service Quality": [
        "The support agent was rude and unprofessional when I called, and I was kept waiting for 40 minutes.",
        "The staff behaviour at the store was unacceptable and nobody offered any help.",
        "The technician arrived late, was impolite and left the work incomplete. The waiting time was too long.",
        "I was transferred between agents repeatedly and the agent hung up on me. Very unprofessional.",
    ],
    "Technical Issue": [
        "I am unable to log in to the app. It shows an error after entering the OTP and then the app crashes.",
        "The website throws an error every time I try to reset my password.",
        "The software keeps crashing at startup and I cannot log in to my account.",
        "The app crashes whenever I open it and the login error does not go away.",
    ],
}
RESOLUTIONS = {
    "Resolved": [
        "The duplicate charge was reversed and the refund has been processed to the original card.",
        "A replacement unit has been shipped and the customer confirmed it is working. The case is resolved.",
        "Our technical team reset the account and the issue has been fixed.",
        "The amount was credited back to the customer and the complaint is resolved.",
    ],
    "In Progress": [
        "The team is investigating with the partner and the case is in progress.",
        "Your request is being processed and is currently under investigation.",
    ],
}
FEEDBACK = [
    "Thank you to the whole team for the excellent service. I really appreciate the quick help and have nothing to complain about.",
    "Great service! The engineer was punctual and wonderful to deal with. I am happy with the outcome.",
    "I wanted to compliment your support staff. Excellent and friendly, thank you so much.",
]


def phone(rng: random.Random) -> str:
    kind = rng.choice(["in", "in_plain", "us", "us_dash"])
    if kind == "in":
        return f"+91 9{rng.randint(1000, 9999)} {rng.randint(10000, 99999)}"
    if kind == "in_plain":
        return f"9{rng.randint(100000000, 999999999)}"
    if kind == "us":
        return f"({rng.randint(201, 989)}) 555-{rng.randint(1000, 9999)}"
    return f"+1 {rng.randint(201, 989)}-555-{rng.randint(1000, 9999)}"


def make_case(i: int, rng: random.Random) -> dict:
    name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    email = f"{name.lower().replace(' ', '.')}{i}@example.com"
    is_complaint = rng.random() > 0.08
    case = {"id": i, "name": name, "email": email, "phone": phone(rng), "is_complaint": is_complaint}
    if not is_complaint:
        case.update(category="Other", issue=rng.choice(FEEDBACK), product="General Feedback", resolution=None,
                    escalated=False, supporting=False, status="No Action Required")
        return case
    category = rng.choice(list(ISSUES))
    status = rng.choices(["Resolved", "Escalated", "In Progress", "Open"], weights=[30, 20, 20, 30])[0]
    resolution = None
    if status in ("Resolved", "In Progress"):
        resolution = rng.choice(RESOLUTIONS[status])
    case.update(
        category=category, issue=rng.choice(ISSUES[category]), product=rng.choice(PRODUCTS[category]),
        resolution=resolution, escalated=status == "Escalated", supporting=rng.random() < 0.5, status=status,
    )
    return case


def render_form(c: dict, rng: random.Random) -> str:
    lines = ["CUSTOMER COMPLAINT FORM" if c["is_complaint"] else "CUSTOMER FEEDBACK",
             f"Date: 2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
             f"Customer Name: {c['name']}", f"Email: {c['email']}"]
    if c["phone_shown"]:
        lines.append(f"Phone: {c['phone']}")
    lines.append(f"Product/Service: {c['product']}")
    lines.append(f"Issue: {c['issue']}" if c["is_complaint"] else c["issue"])
    if c["is_complaint"]:
        lines.append(f"Resolution: {c['resolution'] or rng.choice(['None yet.', 'None', 'Pending review.'])}")
        if c["escalated"]:
            lines.append("Escalation: Escalated to Senior Support Manager.")
        else:
            lines.append(f"Escalation: {rng.choice(['No escalation required.', 'No.', 'Not required.'])}")
        lines.append("Supporting Information: " + (rng.choice(
            ["Screenshot attached.", "Photos and receipt attached.", "Invoice copy enclosed."]) if c["supporting"]
            else rng.choice(["No supporting documents attached.", "None."])))
        if c["status"] in ("Resolved", "In Progress"):
            lines.append(f"Status: {c['status']}")
    return "\n".join(lines) + "\n"


def render_email(c: dict, rng: random.Random) -> str:
    opener = rng.choice(["Hello,", "Dear Customer Care,", "Hi team,"])
    if not c["is_complaint"]:
        body = f"{c['issue']}\n\nRegards,\n{c['name']}"
        return f"Subject: Feedback\n\n{opener}\n\n{body}\n"
    parts = [f"Subject: Complaint about {c['product']}", "", opener, "", c["issue"]]
    if c["resolution"]:
        parts += ["", "Update from your team: " + c["resolution"]]
    if c["escalated"]:
        parts += ["", "I want this escalated to a manager immediately."]
    if c["supporting"]:
        parts += ["", "I have attached a screenshot for reference."]
    contact = f"You can reach me at {c['email']}"
    if c["phone_shown"]:
        contact += f" or {c['phone']}"
    parts += ["", contact + ".", "", rng.choice(["Regards,", "Thanks,", "Sincerely,"]), c["name"]]
    return "\n".join(parts) + "\n"


def write_pdf(path: Path, content: str) -> None:
    styles = getSampleStyleSheet()
    story = []
    for line in content.splitlines():
        story += [Paragraph(line.replace("&", "&amp;").replace("<", "&lt;") or "&nbsp;", styles["Normal"]), Spacer(1, 4)]
    SimpleDocTemplate(str(path), pagesize=A4).build(story)


def write_docx(path: Path, content: str) -> None:
    doc = Document()
    for line in content.splitlines():
        doc.add_paragraph(line)
    doc.save(str(path))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=1000)
    ap.add_argument("--out", type=Path, default=Path("data"))
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    truth_path = args.out.parent / f"{args.out.name}_ground_truth.csv"  # kept outside the data folder

    rows = []
    for i in range(1, args.count + 1):
        c = make_case(i, rng)
        c["phone_shown"] = rng.random() < 0.85
        style = rng.choices(["form", "email"], weights=[60, 40])[0]
        if style == "email" and not c["is_complaint"]:
            c["email"], c["phone_shown"] = "", False  # feedback emails carry no contact details
        ext = rng.choices([".txt", ".pdf", ".docx"], weights=[40, 30, 30])[0]
        content = render_form(c, rng) if style == "form" else render_email(c, rng)
        stem = f"{'complaint' if c['is_complaint'] else 'feedback'}_{i:04d}"
        path = args.out / f"{stem}{ext}"
        if ext == ".txt":
            path.write_text(content, encoding="utf-8")
        elif ext == ".pdf":
            write_pdf(path, content)
        else:
            write_docx(path, content)
        rows.append({
            "document_id": stem, "customer_name": c["name"], "email": c["email"],
            "phone": c["phone"] if c["phone_shown"] else "", "complaint_category": c["category"],
            "is_complaint": c["is_complaint"], "escalation_required": c["escalated"],
            "supporting_document_available": c["supporting"] if c["is_complaint"] else False,
            "case_status": c["status"], "format": ext.lstrip("."), "style": style,
        })

    with truth_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"created {args.count} documents in {args.out} and ground truth {truth_path}")


if __name__ == "__main__":
    main()
