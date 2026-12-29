"""Admin analytics computed from real PostgreSQL rows (no fake metrics)."""
from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import Date, cast, func

from backend.database.db_connection import db
from backend.database.models import (
    ChatMessage, ChatSession, Document, DocumentChunk, FeePayment, QueryLog, StudentProfile, User,
)
from backend.services.fee_service import PAID_STATUSES, PAYMENT_METHODS, compute_fee_summary
from backend.services.serializers import iso


def _r2(value) -> float:
    return round(float(value or 0), 2)


def _rate(part: float, whole: float) -> float:
    return round((part / whole) * 100, 1) if whole else 0.0


def _all_summaries() -> list[dict[str, Any]]:
    students = db.session.query(StudentProfile).order_by(StudentProfile.roll_number).all()
    return [compute_fee_summary(s) for s in students]


def get_overview() -> dict[str, Any]:
    summaries = _all_summaries()
    total_fee = sum(s["total_fee"] for s in summaries)
    total_paid = sum(s["total_paid"] for s in summaries)
    total_outstanding = sum(s["outstanding"] for s in summaries)
    students_with_dues = sum(1 for s in summaries if s["outstanding"] > 0)
    fully_paid = sum(1 for s in summaries if s["has_fee_structure"] and s["outstanding"] <= 0)
    without_structure = sum(1 for s in summaries if not s["has_fee_structure"])

    doc_counts = dict(db.session.query(Document.status, func.count(Document.id)).group_by(Document.status).all())
    chunk_count = int(db.session.query(func.count(DocumentChunk.id)).scalar() or 0)
    session_count = int(db.session.query(func.count(ChatSession.id)).scalar() or 0)
    message_count = int(db.session.query(func.count(ChatMessage.id)).scalar() or 0)
    query_count = int(db.session.query(func.count(QueryLog.id)).scalar() or 0)
    today = datetime.now(timezone.utc).date()
    today_queries = int(
        db.session.query(func.count(QueryLog.id)).filter(cast(QueryLog.created_at, Date) == today).scalar() or 0
    )
    avg_ms = db.session.query(func.avg(QueryLog.response_time_ms)).scalar()

    return {
        "counts": {
            "students": len(summaries),
            "parents": int(db.session.query(func.count(User.id)).filter(User.role.has(name="parent")).scalar() or 0),
            "admins": int(db.session.query(func.count(User.id)).filter(User.role.has(name="admin")).scalar() or 0),
            "users": int(db.session.query(func.count(User.id)).scalar() or 0),
            "fee_structures": int(sum(len(s["structures"]) for s in summaries)),
            "payments": int(db.session.query(func.count(FeePayment.id)).filter(FeePayment.status.in_(PAID_STATUSES)).scalar() or 0),
            "documents": int(sum(doc_counts.values())),
            "documents_processed": int(doc_counts.get("processed", 0)),
            "documents_pending": int(doc_counts.get("pending", 0)),
            "documents_failed": int(doc_counts.get("failed", 0)),
            "document_chunks": chunk_count,
            "chat_sessions": session_count,
            "chat_messages": message_count,
            "queries_total": query_count,
            "queries_today": today_queries,
            "students_with_dues": students_with_dues,
            "students_fully_paid": fully_paid,
            "students_without_fee_structure": without_structure,
        },
        "fees": {
            "total_fee_billed": _r2(total_fee),
            "total_collected": _r2(total_paid),
            "total_outstanding": _r2(total_outstanding),
            "collection_rate_percent": _rate(total_paid, total_fee),
        },
        "chat": {
            "avg_response_time_ms": int(round(avg_ms)) if avg_ms is not None else 0,
        },
    }


def get_fee_analytics() -> dict[str, Any]:
    summaries = _all_summaries()
    dept: dict[str, dict[str, Any]] = {}
    category: dict[int, dict[str, Any]] = {}
    for summary in summaries:
        student = summary["student"]
        d = dept.setdefault(student["department"], {
            "department": student["department"], "students": 0, "total_fee": 0.0, "paid": 0.0, "outstanding": 0.0,
        })
        d["students"] += 1
        d["total_fee"] += summary["total_fee"]
        d["paid"] += summary["total_paid"]
        d["outstanding"] += summary["outstanding"]
        for cat in summary["categories"]:
            c = category.setdefault(cat["category_id"], {
                "category_id": cat["category_id"], "category_name": cat["category_name"],
                "category_code": cat["category_code"], "amount": 0.0, "paid": 0.0, "outstanding": 0.0,
                "student_ids": set(),
            })
            c["amount"] += cat["amount"]
            c["paid"] += cat["paid"]
            c["outstanding"] += cat["outstanding"]
            c["student_ids"].add(student["id"])

    by_department = sorted(dept.values(), key=lambda d: d["outstanding"], reverse=True)
    for d in by_department:
        d["total_fee"] = _r2(d["total_fee"])
        d["paid"] = _r2(d["paid"])
        d["outstanding"] = _r2(d["outstanding"])
        d["collection_rate_percent"] = _rate(d["paid"], d["total_fee"])

    by_category = []
    for c in category.values():
        by_category.append({
            "category_id": c["category_id"], "category_name": c["category_name"],
            "category_code": c["category_code"], "amount": _r2(c["amount"]), "paid": _r2(c["paid"]),
            "outstanding": _r2(c["outstanding"]), "students": len(c["student_ids"]),
            "collection_rate_percent": _rate(c["paid"], c["amount"]),
        })
    by_category.sort(key=lambda c: c["outstanding"], reverse=True)

    method_rows = (
        db.session.query(FeePayment.payment_method, func.count(FeePayment.id), func.coalesce(func.sum(FeePayment.amount), 0))
        .filter(FeePayment.status.in_(PAID_STATUSES))
        .group_by(FeePayment.payment_method)
        .all()
    )
    payment_methods = [
        {"method": m, "label": PAYMENT_METHODS.get(m, m.replace("_", " ").title()), "count": int(n), "amount": _r2(total)}
        for m, n, total in method_rows
    ]
    payment_methods.sort(key=lambda m: m["amount"], reverse=True)

    # Last 6 calendar months (including current) of verified collections.
    today = datetime.now(timezone.utc).date()
    months: list[tuple[int, int]] = []
    y, m = today.year, today.month
    for _ in range(6):
        months.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months.reverse()
    monthly = []
    for (yy, mm) in months:
        start = date(yy, mm, 1)
        end = date(yy, mm, calendar.monthrange(yy, mm)[1])
        total = (
            db.session.query(func.coalesce(func.sum(FeePayment.amount), 0))
            .filter(FeePayment.status.in_(PAID_STATUSES), FeePayment.payment_date >= start, FeePayment.payment_date <= end)
            .scalar()
        )
        count = (
            db.session.query(func.count(FeePayment.id))
            .filter(FeePayment.status.in_(PAID_STATUSES), FeePayment.payment_date >= start, FeePayment.payment_date <= end)
            .scalar()
        )
        monthly.append({"month": f"{yy}-{mm:02d}", "label": f"{calendar.month_abbr[mm]} {yy}", "amount": _r2(total), "count": int(count or 0)})

    return {
        "by_department": by_department,
        "by_category": by_category,
        "payment_methods": payment_methods,
        "monthly_collections": monthly,
        "payment_note": "All payments are admin-verified offline fee-office records; no live online gateway transactions exist.",
    }


def get_query_analytics() -> dict[str, Any]:
    total = int(db.session.query(func.count(QueryLog.id)).scalar() or 0)
    grounded = int(db.session.query(func.count(QueryLog.id)).filter(QueryLog.grounded.is_(True)).scalar() or 0)
    avg_ms = db.session.query(func.avg(QueryLog.response_time_ms)).scalar()

    language_rows = (
        db.session.query(QueryLog.detected_language, func.count(QueryLog.id))
        .group_by(QueryLog.detected_language).all()
    )
    language_map = {"en": "English", "te": "Telugu", "hi": "Hindi", "ta": "Tamil", "mixed": "Code-mixed"}
    languages = sorted(
        [{"language": lang or "unknown", "label": language_map.get(lang or "", "Other"), "count": int(n),
          "percent": _rate(n, total)} for lang, n in language_rows],
        key=lambda x: x["count"], reverse=True,
    )
    provider_rows = (
        db.session.query(QueryLog.llm_provider, func.count(QueryLog.id)).group_by(QueryLog.llm_provider).all()
    )
    providers = sorted(
        [{"provider": p or "unknown", "count": int(n), "percent": _rate(n, total)} for p, n in provider_rows],
        key=lambda x: x["count"], reverse=True,
    )
    top_rows = (
        db.session.query(func.lower(QueryLog.query_text).label("q"), func.count(QueryLog.id).label("n"))
        .group_by(func.lower(QueryLog.query_text))
        .order_by(func.count(QueryLog.id).desc(), func.lower(QueryLog.query_text))
        .limit(8).all()
    )
    top_questions = [{"question": q, "count": int(n)} for q, n in top_rows]

    today = datetime.now(timezone.utc).date()
    start_day = today - timedelta(days=13)
    day_rows = (
        db.session.query(cast(QueryLog.created_at, Date).label("d"), func.count(QueryLog.id))
        .filter(QueryLog.created_at >= datetime.combine(start_day, datetime.min.time(), tzinfo=timezone.utc))
        .group_by(cast(QueryLog.created_at, Date)).all()
    )
    day_map = {str(d): int(n) for d, n in day_rows}
    per_day = []
    for i in range(14):
        d = start_day + timedelta(days=i)
        per_day.append({"date": d.isoformat(), "label": d.strftime("%d %b"), "count": day_map.get(d.isoformat(), 0)})

    recent = (
        db.session.query(QueryLog).order_by(QueryLog.created_at.desc(), QueryLog.id.desc()).limit(8).all()
    )
    recent_queries = [
        {"id": q.id, "query_text": q.query_text, "detected_language": q.detected_language,
         "grounded": bool(q.grounded), "provider": q.llm_provider, "response_time_ms": q.response_time_ms,
         "role": q.role, "created_at": iso(q.created_at)}
        for q in recent
    ]
    return {
        "queries_total": total,
        "grounded_count": grounded,
        "grounded_rate_percent": _rate(grounded, total),
        "avg_response_time_ms": int(round(avg_ms)) if avg_ms is not None else 0,
        "languages": languages,
        "providers": providers,
        "top_questions": top_questions,
        "queries_per_day": per_day,
        "recent_queries": recent_queries,
    }


def get_dashboard_payload() -> dict[str, Any]:
    return {
        "overview": get_overview(),
        "fee_analytics": get_fee_analytics(),
        "query_analytics": get_query_analytics(),
        "generated_at": iso(datetime.now(timezone.utc)),
    }


def get_analytics() -> dict[str, Any]:
    return get_dashboard_payload()


__all__ = ["get_overview", "get_fee_analytics", "get_query_analytics", "get_dashboard_payload", "get_analytics"]
