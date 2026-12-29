# REST API reference

Base URL: `http://127.0.0.1:5000/api` (the Vite dev server proxies `/api` there).

## Conventions

- Auth: `Authorization: Bearer <JWT>` from a login endpoint. Tokens expire after `JWT_EXPIRES_HOURS` (12 h) and are revoked by logout / password change / deactivation.
- Success: `{"success": true, "data": {...}, "message": "..."}`
- Error: `{"success": false, "error": {"code": "SOME_CODE", "message": "...", "details": {...}}}`
- Status codes: 200 OK · 201 created · 400/422 validation · 401 not authenticated · 403 wrong role · 404 not found or not yours · 409 duplicate · 413 file too large · 429 rate limited · 503 database down.
- "Own" means the server derives the student from the token (student) or from `parent_student_mapping` (parent); IDs sent by the browser are re-checked.

## Public / health

| Method | Path | Notes |
|---|---|---|
| GET | `/api/health` | `{status, database, version, time}`; 503 if DB unavailable |
| POST | `/api/language/detect` | `{text}` → language, base language, script, confidence, code-mixed flag, tokens, entities, English hint |
| POST | `/api/language/normalize` | same plus `normalization_changes` |

## Authentication

| Method | Path | Who | Body |
|---|---|---|---|
| POST | `/api/auth/register` | public | `full_name, roll_number, email, password, department, academic_year, year_of_study, semester` — must match an admin roster entry (password confirmation is checked in the form) |
| POST | `/api/auth/login` | student | `identifier` (email or roll number), `password` |
| POST | `/api/parent/login` | parent | `login_id` (`parent@<ROLL>`), `password` |
| POST | `/api/admin/login` | admin | `email, password` |
| POST | `/api/auth/logout` | any | revokes all tokens of the account |
| GET / PUT | `/api/auth/me` | any | profile / update name, phone |
| POST | `/api/auth/change-password` (alias `/api/auth/me/password`) | any | `current_password, new_password` |
| GET | `/api/auth/session` | any | token expiry info |
| POST | `/api/parent/invitation-info` | public | `{invitation_code}` → which student an invitation is for |
| POST | `/api/parent/register` | public | `invitation_code, login_id, email, full_name, password` — single-use, expiring invitation only |

## Student (role: student, own records only)

| Method | Path |
|---|---|
| GET | `/api/student/dashboard` · `/api/student/profile` (PUT to update) · `/api/student/fees` · `/api/student/payments` |
| GET | `/api/student/payments/<payment_id>/receipt` · `/api/student/receipts/<receipt_id>` (PDF) |
| GET | `/api/student/notifications` · POST `/notifications/<id>/read` · POST `/notifications/read-all` |
| POST | `/api/student/chat` `{message, session_id?}` → answer, sources, language, provider, timings |
| GET | `/api/student/chat/sessions` (POST to create) · `/chat/sessions/<id>` (DELETE) · `/chat/history` · `/chat/suggestions` |

## Parent (role: parent, linked children only; `student_id` optional, defaults to first child)

| Method | Path |
|---|---|
| GET | `/api/parent/dashboard?student_id=` · `/api/parent/students` · `/api/parent/students/<id>` · `/api/parent/profile` (PUT) |
| GET | `/api/parent/fees?student_id=` · `/api/parent/payments?student_id=` · `/api/parent/receipts/<id>` |
| GET | `/api/parent/notifications` · POST `/notifications/<id>/read` · POST `/notifications/read-all` |
| POST | `/api/parent/chat` `{message, student_id, session_id?}` |
| GET | `/api/parent/chat/sessions` (POST) · `/chat/sessions/<id>` (DELETE) · `/chat/history` · `/chat/suggestions` |

## Shared chat (student or parent, own sessions only)

| Method | Path |
|---|---|
| GET / POST | `/api/chat/sessions` |
| GET / PATCH / DELETE | `/api/chat/sessions/<id>` |
| GET | `/api/chat/history?student_id=` (always the caller's own sessions) |
| POST | `/api/chat/message` |
| GET | `/api/chat/suggestions?language=te` |

## Admin (role: admin)

| Area | Endpoints |
|---|---|
| Overview | GET `/api/admin/dashboard` · GET `/api/admin/analytics` · GET `/api/admin/pipeline/status` · GET/PUT `/api/admin/profile` · GET `/api/admin/users?role=&search=` |
| Roster | GET/POST `/api/admin/roster` · PUT/DELETE `/api/admin/roster/<id>` |
| Students | GET `/api/admin/students?search=` · POST · GET/PUT/DELETE `/api/admin/students/<id>` · POST `/<id>/reset-password` |
| Parents | GET `/api/admin/parents?search=` · POST `{full_name, login_id: parent@<ROLL>, student_ids[], password?, relationship}` · GET/PUT/DELETE `/<id>` · POST `/<id>/reset-password` |
| Mapping | GET `/api/admin/parent-student-mapping?parent_id=&student_id=` · POST `{parent_id, student_id, relationship}` · PUT/DELETE `/<id>` |
| Invitations | GET/POST `/api/admin/parent-invitations` · DELETE `/<id>` |
| Fee categories | GET `/api/fees/categories` (any role) · GET/POST `/api/admin/fees/categories` · PUT/DELETE `/<id>` |
| Fee structures | GET/POST `/api/fees` (= `/api/admin/fees/structures`) · PUT/DELETE `/api/fees/<id>` — body `{student_id, title, academic_year, year_of_study, semester, details:[{fee_category_id, amount, due_date}]}` |
| Payments | GET/POST `/api/admin/fees/payments` `{student_id, fee_category_id, fee_structure_id?, amount, payment_date, payment_method, reference_number}` · DELETE `/<id>` · GET `/api/admin/fees/pending` · GET `/api/admin/receipts/<payment_id>` |
| Notifications | POST `/api/admin/notifications` `{title, message, category?, severity?: info, warning, success, danger, user_id? or target_role?: student, parent, all (default student), related_student_id?}` |

## Documents (role: admin)

| Method | Path | Notes |
|---|---|---|
| POST | `/api/documents/upload` | multipart: `file` (PDF), `title`, `category` (`fee_structure, fee_circular, scholarship_policy, refund_policy, payment_guideline, fee_brochure, academic_calendar, other`), `academic_year`, `department`, `auto_process` |
| GET | `/api/documents` | list + pipeline status |
| GET | `/api/documents/<id>` | detail with chunks |
| POST | `/api/documents/<id>/process` | extract → clean → chunk → embed → index |
| DELETE | `/api/documents/<id>` | removes file, chunks and FAISS vectors |
| POST | `/api/documents/rebuild-index` | rebuild FAISS from processed chunks |
| GET | `/api/documents/pipeline/status` | model, index, counts |

## Chat answer object (student/parent chat)

```json
{
  "answer": "Direct answer: The outstanding fee balance is ₹40,000.00 ...",
  "language": "te", "base_language": "te", "detected_language": "Telugu",
  "sources": [{"type": "records", "label": "Authorized student fee records (PostgreSQL)"},
              {"type": "document", "label": "refund policy 2026-2027 (page 1)", "page": 1, "score": 0.61}],
  "grounded": true, "records_used": true, "documents_used": false,
  "provider": "extractive_fallback | gemini", "fallback_kind": "records | documents | not_found",
  "response_time_ms": 20, "session_id": 12, "nlp": {"normalized": "...", "tokens": [], "entities": {}, "english_hint": "..."}
}
```
