-- ============================================================================
-- Education Fee Query Assistant - PostgreSQL 17 schema
-- Database: fee_query_assistant
-- Run with: psql -U fee_app -d fee_query_assistant -f database/schema.sql
-- Idempotent: safe to run repeatedly on an existing database.
-- ============================================================================

CREATE TABLE IF NOT EXISTS roles (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(20) NOT NULL UNIQUE CHECK (name IN ('student', 'parent', 'admin')),
    description VARCHAR(150)
);

CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    email         VARCHAR(255) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role_id       INTEGER NOT NULL REFERENCES roles(id) ON DELETE RESTRICT,
    full_name     VARCHAR(150) NOT NULL,
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    token_version INTEGER NOT NULL DEFAULT 0,
    last_login_at TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_users_role ON users(role_id);

-- Authorized institutional roster used to verify student registrations.
CREATE TABLE IF NOT EXISTS student_roster (
    id            SERIAL PRIMARY KEY,
    roll_number   VARCHAR(30) NOT NULL UNIQUE,
    full_name     VARCHAR(150) NOT NULL,
    email         VARCHAR(255) NOT NULL,
    department    VARCHAR(100) NOT NULL,
    academic_year VARCHAR(20) NOT NULL,
    year_of_study SMALLINT NOT NULL CHECK (year_of_study BETWEEN 1 AND 5),
    semester      SMALLINT NOT NULL CHECK (semester BETWEEN 1 AND 10),
    is_registered BOOLEAN NOT NULL DEFAULT FALSE,
    created_by    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS student_profiles (
    id            SERIAL PRIMARY KEY,
    user_id       INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    roster_id     INTEGER UNIQUE REFERENCES student_roster(id) ON DELETE SET NULL,
    roll_number   VARCHAR(30) NOT NULL UNIQUE,
    department    VARCHAR(100) NOT NULL,
    academic_year VARCHAR(20) NOT NULL,
    year_of_study SMALLINT NOT NULL CHECK (year_of_study BETWEEN 1 AND 5),
    semester      SMALLINT NOT NULL CHECK (semester BETWEEN 1 AND 10),
    phone         VARCHAR(20),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_student_roll ON student_profiles(roll_number);

CREATE TABLE IF NOT EXISTS parents (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    phone      VARCHAR(20),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS admin_profiles (
    id          SERIAL PRIMARY KEY,
    user_id     INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    designation VARCHAR(100) NOT NULL DEFAULT 'Fee Administrator',
    phone       VARCHAR(20),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS parent_student_mapping (
    id           SERIAL PRIMARY KEY,
    parent_id    INTEGER NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
    student_id   INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    relationship VARCHAR(30) NOT NULL DEFAULT 'Parent',
    is_verified  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_parent_student UNIQUE (parent_id, student_id)
);
CREATE INDEX IF NOT EXISTS idx_psm_parent ON parent_student_mapping(parent_id);
CREATE INDEX IF NOT EXISTS idx_psm_student ON parent_student_mapping(student_id);

CREATE TABLE IF NOT EXISTS parent_invitations (
    id         SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    email      VARCHAR(255) NOT NULL,
    code_hash  VARCHAR(64) NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at    TIMESTAMPTZ,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_invitations_student ON parent_invitations(student_id);

CREATE TABLE IF NOT EXISTS fee_categories (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    code        VARCHAR(30) NOT NULL UNIQUE,
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS fee_structures (
    id            SERIAL PRIMARY KEY,
    student_id    INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE CASCADE,
    academic_year VARCHAR(20) NOT NULL,
    year_of_study SMALLINT NOT NULL CHECK (year_of_study BETWEEN 1 AND 5),
    semester      SMALLINT NOT NULL CHECK (semester BETWEEN 1 AND 10),
    title         VARCHAR(150) NOT NULL,
    total_amount  NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
    notes         TEXT,
    created_by    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_fee_structure_student_term UNIQUE (student_id, academic_year, year_of_study, semester)
);
CREATE INDEX IF NOT EXISTS idx_fee_structures_student ON fee_structures(student_id);

CREATE TABLE IF NOT EXISTS fee_details (
    id               SERIAL PRIMARY KEY,
    fee_structure_id INTEGER NOT NULL REFERENCES fee_structures(id) ON DELETE CASCADE,
    fee_category_id  INTEGER NOT NULL REFERENCES fee_categories(id) ON DELETE RESTRICT,
    amount           NUMERIC(12, 2) NOT NULL CHECK (amount > 0),
    due_date         DATE,
    description      VARCHAR(255),
    CONSTRAINT uq_fee_detail_category UNIQUE (fee_structure_id, fee_category_id)
);
CREATE INDEX IF NOT EXISTS idx_fee_details_structure ON fee_details(fee_structure_id);

-- Payments are fee-office VERIFIED RECORDS (offline/recorded), not live gateway
-- transactions. status must stay 'verified' or 'recorded' to count as paid.
CREATE TABLE IF NOT EXISTS fee_payments (
    id               SERIAL PRIMARY KEY,
    student_id       INTEGER NOT NULL REFERENCES student_profiles(id) ON DELETE RESTRICT,
    fee_structure_id INTEGER REFERENCES fee_structures(id) ON DELETE SET NULL,
    fee_category_id  INTEGER REFERENCES fee_categories(id) ON DELETE SET NULL,
    amount           NUMERIC(12, 2) NOT NULL CHECK (amount > 0),
    payment_date     DATE NOT NULL,
    payment_method   VARCHAR(50) NOT NULL DEFAULT 'offline_record',
    reference_number VARCHAR(80) NOT NULL UNIQUE,
    status           VARCHAR(20) NOT NULL DEFAULT 'verified'
                     CHECK (status IN ('verified', 'recorded', 'pending', 'failed')),
    remarks          VARCHAR(255),
    recorded_by      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_fee_payments_student ON fee_payments(student_id);
CREATE INDEX IF NOT EXISTS idx_fee_payments_category ON fee_payments(fee_category_id);

CREATE TABLE IF NOT EXISTS fee_receipts (
    id             SERIAL PRIMARY KEY,
    payment_id     INTEGER NOT NULL UNIQUE REFERENCES fee_payments(id) ON DELETE CASCADE,
    receipt_number VARCHAR(40) NOT NULL UNIQUE,
    file_path      VARCHAR(500),
    issued_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS documents (
    id              SERIAL PRIMARY KEY,
    title           VARCHAR(200) NOT NULL,
    filename        VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL,
    file_path       VARCHAR(500) NOT NULL,
    file_hash       VARCHAR(64) NOT NULL UNIQUE,
    file_size       BIGINT,
    category        VARCHAR(50) NOT NULL DEFAULT 'fee_circular',
    academic_year   VARCHAR(20),
    department      VARCHAR(100),
    uploaded_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'processing', 'processed', 'failed')),
    page_count      INTEGER NOT NULL DEFAULT 0,
    chunk_count     INTEGER NOT NULL DEFAULT 0,
    error_message   TEXT,
    uploaded_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at    TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id            SERIAL PRIMARY KEY,
    document_id   INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index   INTEGER NOT NULL,
    page_number   INTEGER,
    content       TEXT NOT NULL,
    content_hash  VARCHAR(64) NOT NULL,
    char_count    INTEGER NOT NULL DEFAULT 0,
    token_count   INTEGER NOT NULL DEFAULT 0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_document_chunk_index UNIQUE (document_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS idx_document_chunks_doc ON document_chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_document_chunks_hash ON document_chunks(content_hash);

CREATE TABLE IF NOT EXISTS chat_sessions (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    student_id INTEGER REFERENCES student_profiles(id) ON DELETE SET NULL,
    title      VARCHAR(150) NOT NULL DEFAULT 'New conversation',
    language   VARCHAR(10),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chat_sessions_user ON chat_sessions(user_id);

CREATE TABLE IF NOT EXISTS chat_messages (
    id         SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    role       VARCHAR(12) NOT NULL CHECK (role IN ('user', 'assistant')),
    content    TEXT NOT NULL,
    language   VARCHAR(10),
    sources    JSONB NOT NULL DEFAULT '[]'::jsonb,
    meta       JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id);

CREATE TABLE IF NOT EXISTS notifications (
    id                  SERIAL PRIMARY KEY,
    user_id             INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title               VARCHAR(200) NOT NULL,
    message             TEXT NOT NULL,
    category            VARCHAR(30) NOT NULL DEFAULT 'general',
    severity            VARCHAR(20) NOT NULL DEFAULT 'info',
    is_read             BOOLEAN NOT NULL DEFAULT FALSE,
    related_student_id  INTEGER REFERENCES student_profiles(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, is_read);

CREATE TABLE IF NOT EXISTS query_logs (
    id                  SERIAL PRIMARY KEY,
    user_id             INTEGER REFERENCES users(id) ON DELETE SET NULL,
    role                VARCHAR(20),
    session_id          INTEGER REFERENCES chat_sessions(id) ON DELETE SET NULL,
    query_text          TEXT NOT NULL,
    detected_language   VARCHAR(10),
    language_confidence REAL,
    is_code_mixed       BOOLEAN DEFAULT FALSE,
    normalized_query    TEXT,
    tokens              JSONB DEFAULT '[]'::jsonb,
    answer              TEXT,
    sources             JSONB DEFAULT '[]'::jsonb,
    retrieval_scores    JSONB DEFAULT '[]'::jsonb,
    grounded            BOOLEAN DEFAULT FALSE,
    response_time_ms    INTEGER,
    llm_provider        VARCHAR(40),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_query_logs_created ON query_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_query_logs_language ON query_logs(detected_language);
