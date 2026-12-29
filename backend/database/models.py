"""SQLAlchemy ORM models for the Education Fee Query Assistant.

Table definitions mirror database/schema.sql. Money is stored as NUMERIC(12,2)
and exposed to Python as Decimal. Timestamps are timezone-aware.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import backref

from backend.database.db_connection import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


ROLE_STUDENT = "student"
ROLE_PARENT = "parent"
ROLE_ADMIN = "admin"


class Role(db.Model):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(20), unique=True, nullable=False)
    description = db.Column(db.String(150))

    users = db.relationship("User", back_populates="role", lazy="select")


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.Text, nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    full_name = db.Column(db.String(150), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    token_version = db.Column(db.Integer, nullable=False, default=0)
    last_login_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=db.func.now())

    role = db.relationship("Role", back_populates="users", lazy="joined")
    student_profile = db.relationship("StudentProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    parent_profile = db.relationship("ParentProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    admin_profile = db.relationship("AdminProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")

    @property
    def role_name(self) -> str:
        return self.role.name if self.role else ""


class StudentRoster(db.Model):
    """Authorized institutional roster used to verify student registrations."""

    __tablename__ = "student_roster"

    id = db.Column(db.Integer, primary_key=True)
    roll_number = db.Column(db.String(30), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(255), nullable=False)
    department = db.Column(db.String(100), nullable=False)
    academic_year = db.Column(db.String(20), nullable=False)
    year_of_study = db.Column(db.SmallInteger, nullable=False)
    semester = db.Column(db.SmallInteger, nullable=False)
    is_registered = db.Column(db.Boolean, nullable=False, default=False)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())


class StudentProfile(db.Model):
    __tablename__ = "student_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    roster_id = db.Column(db.Integer, db.ForeignKey("student_roster.id", ondelete="SET NULL"), unique=True)
    roll_number = db.Column(db.String(30), unique=True, nullable=False, index=True)
    department = db.Column(db.String(100), nullable=False)
    academic_year = db.Column(db.String(20), nullable=False)
    year_of_study = db.Column(db.SmallInteger, nullable=False)
    semester = db.Column(db.SmallInteger, nullable=False)
    phone = db.Column(db.String(20))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=db.func.now())

    user = db.relationship("User", back_populates="student_profile")
    fee_structures = db.relationship("FeeStructure", back_populates="student", cascade="all, delete-orphan", order_by="FeeStructure.id")
    payments = db.relationship("FeePayment", back_populates="student", order_by="FeePayment.payment_date.desc(), FeePayment.id.desc()")
    parent_links = db.relationship("ParentStudentMapping", back_populates="student", cascade="all, delete-orphan")


class ParentProfile(db.Model):
    __tablename__ = "parents"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    phone = db.Column(db.String(20))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=db.func.now())

    user = db.relationship("User", back_populates="parent_profile")
    student_links = db.relationship("ParentStudentMapping", back_populates="parent", cascade="all, delete-orphan")

    @property
    def login_id(self) -> str:
        return self.user.email if self.user else ""


class AdminProfile(db.Model):
    __tablename__ = "admin_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    designation = db.Column(db.String(100), nullable=False, default="Fee Administrator")
    phone = db.Column(db.String(20))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())

    user = db.relationship("User", back_populates="admin_profile")


class ParentStudentMapping(db.Model):
    __tablename__ = "parent_student_mapping"
    __table_args__ = (db.UniqueConstraint("parent_id", "student_id", name="uq_parent_student"),)

    id = db.Column(db.Integer, primary_key=True)
    parent_id = db.Column(db.Integer, db.ForeignKey("parents.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    relationship = db.Column(db.String(30), nullable=False, default="Parent")
    is_verified = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())

    parent = db.relationship("ParentProfile", back_populates="student_links")
    student = db.relationship("StudentProfile", back_populates="parent_links")


class ParentInvitation(db.Model):
    __tablename__ = "parent_invitations"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    email = db.Column(db.String(255), nullable=False)
    code_hash = db.Column(db.String(64), unique=True, nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    used_at = db.Column(db.DateTime(timezone=True))
    created_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())

    student = db.relationship("StudentProfile")
    creator = db.relationship("User")


class FeeCategory(db.Model):
    __tablename__ = "fee_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    code = db.Column(db.String(30), unique=True, nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())


class FeeStructure(db.Model):
    __tablename__ = "fee_structures"
    __table_args__ = (
        db.UniqueConstraint("student_id", "academic_year", "year_of_study", "semester", name="uq_fee_structure_student_term"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    academic_year = db.Column(db.String(20), nullable=False)
    year_of_study = db.Column(db.SmallInteger, nullable=False)
    semester = db.Column(db.SmallInteger, nullable=False)
    title = db.Column(db.String(150), nullable=False)
    total_amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    notes = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=db.func.now())

    student = db.relationship("StudentProfile", back_populates="fee_structures")
    details = db.relationship(
        "FeeDetail", back_populates="structure", cascade="all, delete-orphan",
        order_by="FeeDetail.due_date.nulls_last(), FeeDetail.id", lazy="selectin",
    )


class FeeDetail(db.Model):
    __tablename__ = "fee_details"
    __table_args__ = (db.UniqueConstraint("fee_structure_id", "fee_category_id", name="uq_fee_detail_category"),)

    id = db.Column(db.Integer, primary_key=True)
    fee_structure_id = db.Column(db.Integer, db.ForeignKey("fee_structures.id", ondelete="CASCADE"), nullable=False, index=True)
    fee_category_id = db.Column(db.Integer, db.ForeignKey("fee_categories.id", ondelete="RESTRICT"), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    due_date = db.Column(db.Date)
    description = db.Column(db.String(255))

    structure = db.relationship("FeeStructure", back_populates="details")
    category = db.relationship("FeeCategory", lazy="joined")


class FeePayment(db.Model):
    __tablename__ = "fee_payments"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="RESTRICT"), nullable=False, index=True)
    fee_structure_id = db.Column(db.Integer, db.ForeignKey("fee_structures.id", ondelete="SET NULL"))
    fee_category_id = db.Column(db.Integer, db.ForeignKey("fee_categories.id", ondelete="SET NULL"))
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    payment_date = db.Column(db.Date, nullable=False)
    payment_method = db.Column(db.String(50), nullable=False, default="offline_record")
    reference_number = db.Column(db.String(80), unique=True, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="verified")
    remarks = db.Column(db.String(255))
    recorded_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())

    student = db.relationship("StudentProfile", back_populates="payments")
    category = db.relationship("FeeCategory", lazy="joined")
    structure = db.relationship("FeeStructure")
    receipt = db.relationship("FeeReceipt", back_populates="payment", uselist=False, cascade="all, delete-orphan")


class FeeReceipt(db.Model):
    __tablename__ = "fee_receipts"

    id = db.Column(db.Integer, primary_key=True)
    payment_id = db.Column(db.Integer, db.ForeignKey("fee_payments.id", ondelete="CASCADE"), unique=True, nullable=False)
    receipt_number = db.Column(db.String(40), unique=True, nullable=False)
    file_path = db.Column(db.String(500))
    issued_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())

    payment = db.relationship("FeePayment", back_populates="receipt")


class Document(db.Model):
    __tablename__ = "documents"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    file_hash = db.Column(db.String(64), unique=True, nullable=False)
    file_size = db.Column(db.BigInteger)
    category = db.Column(db.String(50), nullable=False, default="fee_circular")
    academic_year = db.Column(db.String(20))
    department = db.Column(db.String(100))
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    status = db.Column(db.String(20), nullable=False, default="pending")
    page_count = db.Column(db.Integer, nullable=False, default=0)
    chunk_count = db.Column(db.Integer, nullable=False, default=0)
    error_message = db.Column(db.Text)
    uploaded_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())
    processed_at = db.Column(db.DateTime(timezone=True))

    chunks = db.relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan", order_by="DocumentChunk.chunk_index")
    uploader = db.relationship("User")


class DocumentChunk(db.Model):
    __tablename__ = "document_chunks"
    __table_args__ = (db.UniqueConstraint("document_id", "chunk_index", name="uq_document_chunk_index"),)

    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = db.Column(db.Integer, nullable=False)
    page_number = db.Column(db.Integer)
    content = db.Column(db.Text, nullable=False)
    content_hash = db.Column(db.String(64), nullable=False, index=True)
    char_count = db.Column(db.Integer, nullable=False, default=0)
    token_count = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())

    document = db.relationship("Document", back_populates="chunks")


class ChatSession(db.Model):
    __tablename__ = "chat_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="SET NULL"))
    title = db.Column(db.String(150), nullable=False, default="New conversation")
    language = db.Column(db.String(10))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=db.func.now())

    user = db.relationship("User")
    student = db.relationship("StudentProfile")
    messages = db.relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan", order_by="ChatMessage.id")


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    role = db.Column(db.String(12), nullable=False)
    content = db.Column(db.Text, nullable=False)
    language = db.Column(db.String(10))
    sources = db.Column(JSONB, nullable=False, default=list)
    meta = db.Column(JSONB, nullable=False, default=dict)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())

    session = db.relationship("ChatSession", back_populates="messages")


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(30), nullable=False, default="general")
    severity = db.Column(db.String(20), nullable=False, default="info")
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    related_student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())


class QueryLog(db.Model):
    __tablename__ = "query_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    role = db.Column(db.String(20))
    session_id = db.Column(db.Integer, db.ForeignKey("chat_sessions.id", ondelete="SET NULL"))
    query_text = db.Column(db.Text, nullable=False)
    detected_language = db.Column(db.String(10))
    language_confidence = db.Column(db.Float)
    is_code_mixed = db.Column(db.Boolean, default=False)
    normalized_query = db.Column(db.Text)
    tokens = db.Column(JSONB, default=list)
    answer = db.Column(db.Text)
    sources = db.Column(JSONB, default=list)
    retrieval_scores = db.Column(JSONB, default=list)
    grounded = db.Column(db.Boolean, default=False)
    response_time_ms = db.Column(db.Integer)
    llm_provider = db.Column(db.String(40))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, server_default=db.func.now())


__all__ = [
    "db", "Role", "User", "StudentRoster", "StudentProfile", "ParentProfile", "AdminProfile",
    "ParentStudentMapping", "ParentInvitation", "FeeCategory", "FeeStructure", "FeeDetail",
    "FeePayment", "FeeReceipt", "Document", "DocumentChunk", "ChatSession", "ChatMessage",
    "Notification", "QueryLog", "ROLE_STUDENT", "ROLE_PARENT", "ROLE_ADMIN", "backref", "utcnow",
]
