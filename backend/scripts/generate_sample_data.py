"""Generate fictional sample fee PDFs and multilingual sample questions.

All generated documents are clearly marked as fictional demonstration data for
the academic project. They are ordinary text PDFs (no scanned images) so the
PyMuPDF extraction -> cleaning -> chunking pipeline can process them.

Run:  python run.py generate-samples
"""
from __future__ import annotations

import json
import textwrap
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

from backend.config import Config

WIDTH, HEIGHT = 595, 842
LEFT, RIGHT = 50, 545
BODY_WIDTH_CHARS = 92
LINE_HEIGHT = 14.2

DOCUMENTS: list[dict[str, Any]] = [
    {
        "filename": "fee_structure_2026-2027.pdf",
        "title": "Fee Structure 2026-2027",
        "subtitle": (
            "Fictional fee schedule for the Education Fee Query Assistant academic project. "
            "This is demonstration data, not a real institution or fee schedule."
        ),
        "sections": [
            ("1. B.Tech Tuition Fee (per academic year)", [
                "The annual tuition fee for B.Tech Computer Science and Engineering (CSE) is Rs. 90,000.",
                "The annual tuition fee for B.Tech Electronics and Communication Engineering (ECE) is Rs. 85,000.",
                "The annual tuition fee for B.Tech Electrical and Electronics Engineering (EEE) is Rs. 80,000.",
                "The annual tuition fee for B.Tech Mechanical Engineering (MECH) is Rs. 75,000.",
                "The annual tuition fee for B.Tech Civil Engineering (CIVIL) is Rs. 70,000.",
                "Tuition fee may be paid in two equal instalments before the odd semester and even semester fee deadlines.",
            ]),
            ("2. Compulsory Academic Fees (per academic year)", [
                "The examination fee is Rs. 3,000 per academic year, which is Rs. 1,500 per semester.",
                "The laboratory fee is Rs. 8,000 per academic year for B.Tech programs with laboratory courses.",
                "The library fee is Rs. 2,000 per academic year.",
                "Other academic charges are Rs. 3,000 per academic year.",
                "The total compulsory academic fee excluding tuition is Rs. 16,000 per academic year.",
            ]),
            ("3. Optional Hostel and Transport Fees", [
                "The hostel fee for accommodation and mess is Rs. 30,000 per academic year.",
                "The transport fee for the college bus service is Rs. 12,000 per academic year.",
                "Hostel and transport fees are optional and are charged only to students who opt for the service.",
            ]),
            ("4. One-time Fees for First-year Students", [
                "The admission fee is Rs. 10,000 and is payable once at the time of admission.",
                "The caution deposit is Rs. 5,000, payable once at admission and refundable when the student leaves the institute.",
                "The caution deposit is refunded within 30 days after the no-dues clearance process is completed.",
            ]),
            ("5. Notes", [
                "All amounts are in Indian Rupees and are fictional demonstration values.",
                "The authoritative fee structure for a student is the published structure recorded in the fee office database for that student, academic year and semester.",
                "For fee enquiries visit the fee office in Administrative Block, Room 102, or email fee.office@demo.feeassistant.local.",
            ]),
        ],
    },
    {
        "filename": "refund_policy_2026-2027.pdf",
        "title": "Fee Refund Policy 2026-2027",
        "subtitle": (
            "Fictional refund policy for the Education Fee Query Assistant academic project. "
            "This is demonstration data, not a real institutional policy."
        ),
        "sections": [
            ("1. Scope", [
                "This refund policy applies to students who withdraw from the institute or cancel their admission.",
                "It covers tuition fee, hostel fee, transport fee and caution deposit. Examination fee and late fee are not covered.",
            ]),
            ("2. Refund of Tuition Fee after Admission Cancellation", [
                "If a student withdraws before the commencement of classes, 90 percent of the tuition fee paid is refunded after deducting the non-refundable admission fee.",
                "If the written withdrawal request is received within 15 days after the commencement of classes, 50 percent of the tuition fee paid is refunded.",
                "If the withdrawal request is received after 30 days from the commencement of classes, no tuition fee refund is payable.",
                "The date of receipt of the written withdrawal request at the fee office is the date used to calculate the tuition fee refund.",
            ]),
            ("3. Hostel, Transport and Caution Deposit Refunds", [
                "Hostel fee is refunded on a pro-rata monthly basis for the unexpired full months after withdrawal.",
                "Transport fee is refunded on a pro-rata quarterly basis if the bus pass has not been used for the remaining period.",
                "The caution deposit of Rs. 5,000 is refundable in full after library and laboratory no-dues clearance, normally within 30 days.",
            ]),
            ("4. Non-refundable Fees", [
                "Examination fee and late fee are non-refundable.",
                "The admission fee of Rs. 10,000 is non-refundable once admission is confirmed.",
            ]),
            ("5. Refund Process", [
                "Submit a completed withdrawal and refund request form at the fee office along with the original fee receipt.",
                "The fee office verifies outstanding dues and records a refund eligibility note within 7 working days.",
                "Approved refunds are credited within 21 working days to the original payment method, or by account transfer for cash payments.",
                "For refund queries email the fee office at fee.office@demo.feeassistant.local.",
            ]),
            ("6. Illustrative Example", [
                "A student who pays Rs. 90,000 tuition and withdraws before classes start receives Rs. 81,000 as a 90 percent tuition refund. The non-refundable admission fee is separate from tuition.",
            ]),
        ],
    },
    {
        "filename": "scholarship_policy_2026-2027.pdf",
        "title": "Scholarship Policy 2026-2027",
        "subtitle": (
            "Fictional scholarship policy for the Education Fee Query Assistant academic project. "
            "This is demonstration data, not a real scholarship scheme."
        ),
        "sections": [
            ("1. Merit Scholarship", [
                "A merit scholarship provides a 25 percent waiver on the annual tuition fee only.",
                "Eligibility requires a CGPA of 9.0 or above in the previous academic year and at least 75 percent attendance.",
                "The merit scholarship applies only to tuition fee and not to hostel, transport, examination or library fees.",
            ]),
            ("2. Means-cum-Merit Scholarship", [
                "A means-cum-merit scholarship provides a 50 percent waiver on the annual tuition fee only.",
                "Eligibility requires total annual family income of Rs. 3,50,000 or less and at least 75 percent attendance.",
                "An income certificate issued by a revenue authority must be submitted with the application.",
            ]),
            ("3. Government Scholarships", [
                "Government post-matric scholarships are applied through the state scholarship portal.",
                "Students receiving a government scholarship must submit the sanction letter and disbursement details to the scholarship cell.",
            ]),
            ("4. Application Deadlines", [
                "Applications for institute scholarships for the odd semester must be submitted before 31 August 2026.",
                "Applications for the even semester must be submitted before 31 January 2027.",
                "Late applications are not considered for the current academic year.",
            ]),
            ("5. Conditions", [
                "Only one scholarship or fee waiver may be active at a time for a student.",
                "Scholarship claims are not automatically adjusted against pending dues.",
                "Students with disciplinary action or a backlog of more than two papers are not eligible.",
                "Submit applications with documents to the scholarship cell in Administrative Block, Room 108, or email scholarship@demo.feeassistant.local.",
            ]),
        ],
    },
    {
        "filename": "payment_guidelines_2026-2027.pdf",
        "title": "Fee Payment Guidelines 2026-2027",
        "subtitle": (
            "Fictional payment guidelines for the Education Fee Query Assistant academic project. "
            "No live online payment gateway is integrated. This is demonstration data."
        ),
        "sections": [
            ("1. Fee Office Timings and Location", [
                "The fee office is open from 9:30 AM to 4:00 PM on Monday to Friday, except on public holidays.",
                "The fee office is located in Administrative Block, Room 102.",
            ]),
            ("2. Accepted Payment Methods", [
                "Students may pay fees at the fee office by cash up to Rs. 10,000, by cheque, by demand draft, by debit card or by credit card.",
                "Cash payments above Rs. 10,000 are not accepted at the fee office.",
                "Cheques and demand drafts must be drawn in favour of Demo Institute of Technology and must include the student roll number on the reverse.",
                "Fees are never accepted through personal UPI IDs or personal bank accounts of staff members.",
            ]),
            ("3. Receipts and Payment Records", [
                "A fee receipt is issued immediately for every payment recorded at the fee office.",
                "The fee office enters every verified payment in the student fee database and the entry appears in the student portal.",
                "Students should preserve the fee receipt and check the payment reference number shown in the portal.",
            ]),
            ("4. Late Payment", [
                "A late fee of Rs. 50 per day is charged after a fee deadline, up to a maximum of Rs. 2,000 per fee category.",
                "Late fee once paid is not refundable.",
            ]),
            ("5. Online Payments and Bank Challans", [
                "The institute does not currently operate an online payment gateway. Fee payments are recorded at the fee office or through the approved bank challan.",
                "Approved bank challan payments are credited to the student fee record within 3 working days after bank realisation.",
            ]),
            ("6. Helpdesk Contact", [
                "For payment or receipt problems email fee.office@demo.feeassistant.local or call the fee office helpdesk at +91-00000-00000.",
            ]),
        ],
    },
    {
        "filename": "exam_fee_circular_2026-2027.pdf",
        "title": "Examination Fee Circular 2026-2027",
        "subtitle": (
            "Fictional examination fee circular for the Education Fee Query Assistant academic project. "
            "This is demonstration data, not a real circular."
        ),
        "sections": [
            ("1. Examination Fee", [
                "The regular end-semester examination fee is Rs. 1,500 per semester.",
                "The backlog examination fee is Rs. 300 per paper.",
                "The examination fee is non-refundable and non-transferable, and it does not cover tuition fee.",
            ]),
            ("2. Last Dates for Examination Fee", [
                "The last date to pay the examination fee for the odd semester is 20 September 2026.",
                "The last date to pay the examination fee for the even semester is 20 February 2027.",
                "A late examination fee of Rs. 100 is charged up to 7 days after the last date. No payment is accepted after the 7-day late window.",
            ]),
            ("3. Hall Tickets", [
                "Hall tickets are issued only to students who have paid the examination fee and cleared all outstanding institute dues.",
                "Hall tickets are released at the examination cell 3 days before the examinations begin.",
            ]),
            ("4. Supplementary Examinations", [
                "The supplementary examination fee is Rs. 1,500 per semester.",
                "Students must apply for supplementary examinations within 10 days of the publication of results.",
            ]),
            ("5. Examination Cell Contact", [
                "For examination fee queries email the examination cell at exam.cell@demo.feeassistant.local.",
            ]),
        ],
    },
    {
        "filename": "fee_brochure_2026-2027.pdf",
        "title": "Fee Brochure 2026-2027 (B.Tech Overview)",
        "subtitle": (
            "Fictional fee brochure for the Education Fee Query Assistant academic project. "
            "This is demonstration data, not a real fee brochure."
        ),
        "sections": [
            ("1. Annual Fee Overview", [
                "B.Tech Computer Science and Engineering (CSE): tuition fee Rs. 90,000; examination fee Rs. 3,000; laboratory fee Rs. 8,000; library fee Rs. 2,000; other academic charges Rs. 3,000. Total compulsory fee is Rs. 1,06,000 per academic year.",
                "B.Tech Electronics and Communication Engineering (ECE): tuition fee Rs. 85,000; examination fee Rs. 3,000; laboratory fee Rs. 8,000; library fee Rs. 2,000; other academic charges Rs. 3,000. Total compulsory fee is Rs. 1,01,000 per academic year.",
                "B.Tech Electrical and Electronics Engineering (EEE): tuition fee Rs. 80,000. Total compulsory fee is Rs. 96,000 per academic year.",
                "B.Tech Mechanical Engineering (MECH): tuition fee Rs. 75,000. Total compulsory fee is Rs. 91,000 per academic year.",
                "B.Tech Civil Engineering (CIVIL): tuition fee Rs. 70,000. Total compulsory fee is Rs. 86,000 per academic year.",
            ]),
            ("2. Optional Services", [
                "Hostel accommodation and mess fee is Rs. 30,000 per academic year (optional).",
                "College bus transport fee is Rs. 12,000 per academic year (optional).",
            ]),
            ("3. One-time Fees", [
                "One-time admission fee is Rs. 10,000.",
                "Refundable caution deposit is Rs. 5,000.",
            ]),
            ("4. Exclusions", [
                "Fees do not include books, stationery, examination revaluation charges or university development fees.",
            ]),
        ],
    },
    {
        "filename": "academic_calendar_2026-2027.pdf",
        "title": "Academic Calendar 2026-2027",
        "subtitle": (
            "Fictional academic calendar for the Education Fee Query Assistant academic project. "
            "This is demonstration data, not a real calendar."
        ),
        "sections": [
            ("1. Odd Semester (2026)", [
                "Odd semester classes run from 1 August 2026 to 28 November 2026.",
                "The odd semester tuition fee deadline without late fee is 10 August 2026.",
                "Mid-semester examinations are held from 21 September 2026 to 26 September 2026.",
                "End-semester examinations are held from 7 December 2026 to 19 December 2026.",
                "Odd semester results are published on 10 January 2027.",
            ]),
            ("2. Even Semester (2027)", [
                "Even semester classes run from 12 January 2027 to 7 May 2027.",
                "The even semester tuition fee deadline without late fee is 10 January 2027.",
                "Mid-semester examinations are held from 22 February 2027 to 27 February 2027.",
                "End-semester examinations are held from 17 May 2027 to 29 May 2027.",
                "Even semester results are published on 20 June 2027.",
            ]),
            ("3. Fee Payment Windows", [
                "The odd semester fee payment window is from 20 July 2026 to 10 August 2026.",
                "The even semester fee payment window is from 1 January 2027 to 10 January 2027.",
                "Hostel and transport fees are due on the same dates as the tuition fee.",
                "Institute scholarship application deadlines are 31 August 2026 for the odd semester and 31 January 2027 for the even semester.",
            ]),
            ("4. Institute Holidays", [
                "Independence Day: 15 August 2026.",
                "Gandhi Jayanti: 2 October 2026.",
                "Diwali break: 8 November 2026 to 12 November 2026.",
                "Republic Day: 26 January 2027.",
                "Holi: 22 March 2027.",
                "Summer vacation: 1 June 2027 to 25 July 2027.",
            ]),
            ("5. Note", [
                "All dates in this calendar are fictional demonstration data for project testing only.",
            ]),
        ],
    },
]


def _new_page(doc, title: str, subtitle: str | None) -> tuple[Any, float]:
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_text(
        (LEFT, 44), "EDUCATION FEE QUERY ASSISTANT  |  DEMONSTRATION DOCUMENT (FICTIONAL)",
        fontsize=7.5, fontname="helv", color=(0.42, 0.45, 0.52),
    )
    page.insert_textbox(
        fitz.Rect(LEFT, 54, RIGHT, 86), title, fontsize=14, fontname="hebo", color=(0.08, 0.1, 0.2),
    )
    y = 92.0
    if subtitle:
        page.insert_textbox(
            fitz.Rect(LEFT, 84, RIGHT, 128), subtitle, fontsize=8.3, fontname="helv", color=(0.35, 0.38, 0.45),
        )
        y = 134.0
    page.draw_line(fitz.Point(LEFT, y), fitz.Point(RIGHT, y), color=(0.2, 0.3, 0.6), width=1)
    page.insert_text(
        (LEFT, 820), "Fictional demonstration data for academic project testing only - not a real institution or fee schedule.",
        fontsize=7.3, fontname="helv", color=(0.48, 0.5, 0.55),
    )
    return page, y + 24


def _render_pdf(spec: dict[str, Any], directory: Path) -> Path:
    doc = fitz.open()
    doc.set_metadata({
        "title": spec["title"],
        "author": "Education Fee Query Assistant (fictional demonstration data)",
        "subject": "Fictional fee document for academic project testing",
        "creator": "backend/scripts/generate_sample_data.py",
    })
    page, y = _new_page(doc, spec["title"], spec.get("subtitle"))
    bottom_limit = 786.0

    def ensure_space(needed: float) -> None:
        nonlocal page, y
        if y + needed > bottom_limit:
            page, y = _new_page(doc, spec["title"], None)

    for heading, paragraphs in spec["sections"]:
        ensure_space(42)
        page.insert_text((LEFT, y), heading, fontsize=11.2, fontname="hebo", color=(0.12, 0.2, 0.42))
        y += 18.5
        for paragraph in paragraphs:
            for line in textwrap.wrap(paragraph, width=BODY_WIDTH_CHARS):
                ensure_space(LINE_HEIGHT)
                page.insert_text((LEFT, y), line, fontsize=10.3, fontname="helv", color=(0.08, 0.09, 0.12))
                y += LINE_HEIGHT
            y += 4.0
        y += 5.0

    directory.mkdir(parents=True, exist_ok=True)
    path = directory / spec["filename"]
    doc.save(str(path), garbage=3, deflate=True)
    doc.close()
    return path


def sample_documents_directory() -> Path:
    return Config.DATA_DIR / "documents" / "samples"


def generate_sample_documents(directory: str | Path | None = None) -> list[Path]:
    folder = Path(directory) if directory else sample_documents_directory()
    folder.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for spec in DOCUMENTS:
        paths.append(_render_pdf(spec, folder))
    return paths


SAMPLE_QUERIES: list[dict[str, str]] = [
    {"id": "Q01", "language": "en", "kind": "personal", "expected": "records", "query": "How much fee is pending?"},
    {"id": "Q02", "language": "en", "kind": "personal", "expected": "records", "query": "What is my total fee and how much has been paid?"},
    {"id": "Q03", "language": "en", "kind": "personal", "expected": "records", "query": "What is the last date for fee payment?"},
    {"id": "Q04", "language": "en", "kind": "personal", "expected": "records", "query": "Show my payment history."},
    {"id": "Q05", "language": "en", "kind": "policy", "expected": "documents", "query": "What is the refund policy if I withdraw before classes start?"},
    {"id": "Q06", "language": "en", "kind": "policy", "expected": "documents", "query": "What is the late fee per day for delayed payment?"},
    {"id": "Q07", "language": "en", "kind": "policy", "expected": "documents", "query": "What is the merit scholarship eligibility and waiver?"},
    {"id": "Q08", "language": "en", "kind": "policy", "expected": "documents", "query": "What is the last date to pay the examination fee for the even semester?"},
    {"id": "Q09", "language": "te", "kind": "personal", "expected": "records", "query": "నా ఫీజు ఎంత బాకీ ఉంది?"},
    {"id": "Q10", "language": "te", "kind": "personal", "expected": "records", "query": "హాస్టల్ ఫీజు ఎంత?"},
    {"id": "Q11", "language": "te", "kind": "policy", "expected": "documents", "query": "రీఫండ్ విధానం ఏమిటి?"},
    {"id": "Q12", "language": "hi", "kind": "personal", "expected": "records", "query": "मेरी कितनी फीस बाकी है?"},
    {"id": "Q13", "language": "hi", "kind": "personal", "expected": "records", "query": "ट्यूशन फीस कितनी है?"},
    {"id": "Q14", "language": "hi", "kind": "policy", "expected": "documents", "query": "छात्रावृत्ति नीति क्या है?"},
    {"id": "Q15", "language": "ta", "kind": "personal", "expected": "records", "query": "என் கட்டணம் எவ்வளவு நிலுவையில் உள்ளது?"},
    {"id": "Q16", "language": "ta", "kind": "personal", "expected": "records", "query": "விடுதி கட்டணம் எவ்வளவு?"},
    {"id": "Q17", "language": "ta", "kind": "policy", "expected": "documents", "query": "திரும்பப் பெறும் கொள்கை என்ன?"},
    {"id": "Q18", "language": "mixed", "kind": "policy", "expected": "documents", "query": "CSE fee entha?"},
    {"id": "Q19", "language": "mixed", "kind": "personal", "expected": "records", "query": "Hostel fee details cheppu."},
    {"id": "Q20", "language": "mixed", "kind": "personal", "expected": "records", "query": "Total fees kitna hai?"},
    {"id": "Q21", "language": "mixed", "kind": "personal", "expected": "records", "query": "Tuition fee evlo?"},
    {"id": "Q22", "language": "en", "kind": "missing", "expected": "not_found", "query": "What is the hostel curfew timing?"},
    {"id": "Q23", "language": "en", "kind": "missing", "expected": "not_found", "query": "Who won the inter-college football tournament in 2025?"},
    {"id": "Q24", "language": "te", "kind": "missing", "expected": "not_found", "query": "లైబ్రరీలో పుస్తకాలు ఎప్పుడు తీసుకోవాలి?"},
]


def generate_sample_queries(path: str | Path | None = None) -> Path:
    target = Path(path) if path else Config.SAMPLE_QUERY_DIR / "multilingual_sample_questions.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps({
            "description": "Sample multilingual fee questions for the Education Fee Query Assistant demo.",
            "note": "Queries are written by the project author (not collected from real users). Personal queries are meant to be asked against a seeded demo student account.",
            "queries": SAMPLE_QUERIES,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    md_lines = [
        "# Multilingual Sample Questions (Demo)",
        "",
        "Fictional demonstration questions written for project testing. Personal queries refer to the logged-in student's own authorized records.",
        "",
        "| ID | Language | Type | Expected source | Query |",
        "|----|----------|------|-----------------|-------|",
    ]
    md_lines += [
        f"| {q['id']} | {q['language']} | {q['kind']} | {q['expected']} | {q['query']} |" for q in SAMPLE_QUERIES
    ]
    (target.parent / "multilingual_sample_questions.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return target


def generate_all() -> dict[str, Any]:
    pdfs = generate_sample_documents()
    queries = generate_sample_queries()
    return {"documents": [str(p) for p in pdfs], "queries_file": str(queries), "query_count": len(SAMPLE_QUERIES)}


if __name__ == "__main__":
    result = generate_all()
    print(json.dumps(result, indent=2))
