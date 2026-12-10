"""Database schema (version 1).

Every business table carries ``company_id`` and every query is scoped by it. The tables fall into the six areas the
code keeps apart: documents (files and versions), metadata (type, department, owner, access), knowledge records
(decisions, memories, meetings, action items, people, projects, suppliers, customers, contracts, processes), entity
relationships (``entities`` + ``relations`` with evidence), retrieval (``chunks`` + ``embeddings``) and answers
(``conversations`` + ``messages``).
"""

from __future__ import annotations

SCHEMA_VERSION = 1

#: Tables that hold company-scoped rows (used by "reset demo data" and by the company-scoping tests).
TABLES = [
    "departments", "employees", "projects", "project_members", "suppliers", "customers", "contracts", "processes",
    "documents", "document_acl", "document_text", "document_pages", "chunks", "embeddings", "document_mentions",
    "processing_jobs", "processing_stages", "entities", "relations", "meetings", "decisions", "action_items",
    "memories", "memory_history", "insights", "data_sources", "sync_runs", "conversations", "messages",
    "api_tokens", "notifications", "notification_reads", "activity", "audit_log", "settings",
]

SCHEMA = """
CREATE TABLE companies (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_by TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE settings (
    company_id TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (company_id, key)
);

-- ------------------------------------------------------------------ directory
CREATE TABLE departments (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    name TEXT NOT NULL,
    head_id TEXT,
    headcount INTEGER NOT NULL DEFAULT 0,
    description TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_departments_company ON departments(company_id);

CREATE TABLE employees (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    account_id TEXT NOT NULL,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    department TEXT NOT NULL DEFAULT '',
    manager_id TEXT,
    role TEXT NOT NULL DEFAULT 'employee',
    is_executive INTEGER NOT NULL DEFAULT 0,
    can_sign_in INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    expertise TEXT NOT NULL DEFAULT '[]',
    responsibilities TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'seed',
    created_at TEXT NOT NULL
);
CREATE INDEX ix_employees_company ON employees(company_id);
CREATE INDEX ix_employees_account ON employees(account_id);

CREATE TABLE projects (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    name TEXT NOT NULL,
    department TEXT NOT NULL DEFAULT '',
    lead_id TEXT,
    sponsor_id TEXT,
    status TEXT NOT NULL DEFAULT 'in_progress',
    health TEXT NOT NULL DEFAULT 'on_track',
    summary TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    budget_eur REAL,
    start_date TEXT,
    target_date TEXT,
    last_update TEXT,
    aliases TEXT NOT NULL DEFAULT '[]',
    source TEXT NOT NULL DEFAULT 'seed',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX ix_projects_company ON projects(company_id);

CREATE TABLE project_members (
    company_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'member',
    PRIMARY KEY (project_id, employee_id)
);

CREATE TABLE suppliers (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    name TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT '',
    supplies TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    notes TEXT NOT NULL DEFAULT '',
    aliases TEXT NOT NULL DEFAULT '[]',
    source TEXT NOT NULL DEFAULT 'seed',
    created_at TEXT NOT NULL
);
CREATE INDEX ix_suppliers_company ON suppliers(company_id);

CREATE TABLE customers (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    name TEXT NOT NULL,
    city TEXT NOT NULL DEFAULT '',
    country TEXT NOT NULL DEFAULT '',
    segment TEXT NOT NULL DEFAULT '',
    revenue_share REAL,
    account_manager_id TEXT,
    notes TEXT NOT NULL DEFAULT '',
    aliases TEXT NOT NULL DEFAULT '[]',
    source TEXT NOT NULL DEFAULT 'seed',
    created_at TEXT NOT NULL
);
CREATE INDEX ix_customers_company ON customers(company_id);

CREATE TABLE contracts (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    title TEXT NOT NULL,
    contract_type TEXT NOT NULL DEFAULT 'agreement',
    counterparty_type TEXT NOT NULL DEFAULT 'supplier',
    counterparty_id TEXT,
    document_id TEXT,
    owner_id TEXT,
    start_date TEXT,
    end_date TEXT,
    payment_terms TEXT,
    notice_days INTEGER,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL
);
CREATE INDEX ix_contracts_company ON contracts(company_id);

CREATE TABLE processes (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    name TEXT NOT NULL,
    department TEXT NOT NULL DEFAULT '',
    owner_id TEXT,
    description TEXT NOT NULL DEFAULT '',
    document_id TEXT,
    created_at TEXT NOT NULL
);

-- ------------------------------------------------------------------ documents and metadata
CREATE TABLE documents (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    title TEXT NOT NULL,
    filename TEXT NOT NULL,
    ext TEXT NOT NULL,
    mime TEXT NOT NULL DEFAULT '',
    size INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT,
    doc_type TEXT NOT NULL DEFAULT 'other',
    department TEXT NOT NULL DEFAULT '',
    owner_id TEXT,
    uploaded_by TEXT,
    visibility TEXT NOT NULL DEFAULT 'company',
    status TEXT NOT NULL DEFAULT 'queued',
    error TEXT,
    error_stage TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    version_group TEXT,
    supersedes_id TEXT,
    superseded_by TEXT,
    duplicate_of TEXT,
    source TEXT NOT NULL DEFAULT 'upload',
    simulated INTEGER NOT NULL DEFAULT 0,
    project_id TEXT,
    summary TEXT NOT NULL DEFAULT '',
    keywords TEXT NOT NULL DEFAULT '[]',
    important_dates TEXT NOT NULL DEFAULT '[]',
    people TEXT NOT NULL DEFAULT '[]',
    organisations TEXT NOT NULL DEFAULT '[]',
    decision_sentences TEXT NOT NULL DEFAULT '[]',
    unlinked TEXT NOT NULL DEFAULT '[]',
    money TEXT NOT NULL DEFAULT '[]',
    methods TEXT NOT NULL DEFAULT '{}',
    doc_date TEXT,
    effective_date TEXT,
    expiry_date TEXT,
    n_chars INTEGER NOT NULL DEFAULT 0,
    n_chunks INTEGER NOT NULL DEFAULT 0,
    n_pages INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    indexed_at TEXT
);
CREATE INDEX ix_documents_company ON documents(company_id, status);
CREATE INDEX ix_documents_hash ON documents(company_id, sha256);
CREATE INDEX ix_documents_group ON documents(version_group);

CREATE TABLE document_acl (
    company_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (document_id, kind, value)
);

CREATE TABLE document_text (
    document_id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    text TEXT NOT NULL
);

CREATE TABLE document_pages (
    company_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    page INTEGER NOT NULL,
    char_start INTEGER NOT NULL,
    char_end INTEGER NOT NULL,
    PRIMARY KEY (document_id, page)
);

CREATE TABLE document_mentions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    entity_id TEXT,
    kind TEXT NOT NULL,
    text TEXT NOT NULL,
    n INTEGER NOT NULL DEFAULT 1,
    first_offset INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX ix_mentions_document ON document_mentions(document_id);
CREATE INDEX ix_mentions_entity ON document_mentions(entity_id);

-- ------------------------------------------------------------------ retrieval
CREATE TABLE chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    ord INTEGER NOT NULL,
    text TEXT NOT NULL,
    char_start INTEGER NOT NULL,
    char_end INTEGER NOT NULL,
    page INTEGER,
    section TEXT,
    n_tokens INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX ix_chunks_document ON chunks(document_id, ord);
CREATE INDEX ix_chunks_company ON chunks(company_id);

CREATE TABLE embeddings (
    chunk_id INTEGER PRIMARY KEY,
    company_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    model TEXT NOT NULL,
    dim INTEGER NOT NULL,
    vector BLOB NOT NULL
);
CREATE INDEX ix_embeddings_document ON embeddings(document_id);

-- ------------------------------------------------------------------ pipeline
CREATE TABLE processing_jobs (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'ingest',
    status TEXT NOT NULL DEFAULT 'queued',
    from_stage INTEGER NOT NULL DEFAULT 1,
    error TEXT,
    requested_by TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX ix_jobs_document ON processing_jobs(document_id);
CREATE INDEX ix_jobs_status ON processing_jobs(status);

CREATE TABLE processing_stages (
    company_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    stage INTEGER NOT NULL,
    key TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    started_at TEXT,
    duration_ms INTEGER,
    counts TEXT NOT NULL DEFAULT '{}',
    message TEXT,
    PRIMARY KEY (job_id, stage)
);

-- ------------------------------------------------------------------ entity relationships
CREATE TABLE entities (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    type TEXT NOT NULL,
    ref_id TEXT NOT NULL,
    name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '[]',
    department TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX ix_entities_company ON entities(company_id, type);

CREATE TABLE relations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id TEXT NOT NULL,
    source_id TEXT NOT NULL,
    type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    evidence_document_id TEXT,
    evidence_chunk_id INTEGER,
    evidence_quote TEXT,
    evidence_start INTEGER,
    evidence_end INTEGER,
    origin TEXT NOT NULL DEFAULT 'seed',
    confidence REAL NOT NULL DEFAULT 1.0,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_relations_source ON relations(company_id, source_id);
CREATE INDEX ix_relations_target ON relations(company_id, target_id);
CREATE INDEX ix_relations_evidence ON relations(evidence_document_id);

-- ------------------------------------------------------------------ knowledge records
CREATE TABLE meetings (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    title TEXT NOT NULL,
    date TEXT,
    department TEXT NOT NULL DEFAULT '',
    meeting_type TEXT NOT NULL DEFAULT 'meeting',
    chair_id TEXT,
    participants TEXT NOT NULL DEFAULT '[]',
    document_id TEXT,
    topics TEXT NOT NULL DEFAULT '[]',
    summary TEXT NOT NULL DEFAULT '',
    risks TEXT NOT NULL DEFAULT '[]',
    follow_ups TEXT NOT NULL DEFAULT '[]',
    project_ids TEXT NOT NULL DEFAULT '[]',
    methods TEXT NOT NULL DEFAULT '{}',
    origin TEXT NOT NULL DEFAULT 'extracted',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX ix_meetings_company ON meetings(company_id, date);

CREATE TABLE decisions (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    date TEXT,
    department TEXT NOT NULL DEFAULT '',
    decided_by TEXT NOT NULL DEFAULT '[]',
    owner_id TEXT,
    status TEXT NOT NULL DEFAULT 'decided',
    rationale TEXT NOT NULL DEFAULT '',
    alternatives TEXT NOT NULL DEFAULT '[]',
    affects TEXT NOT NULL DEFAULT '[]',
    project_id TEXT,
    meeting_id TEXT,
    document_id TEXT,
    chunk_id INTEGER,
    excerpt TEXT NOT NULL DEFAULT '',
    excerpt_start INTEGER,
    excerpt_end INTEGER,
    origin TEXT NOT NULL DEFAULT 'extracted',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX ix_decisions_company ON decisions(company_id, date);

CREATE TABLE action_items (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    text TEXT NOT NULL,
    owner_id TEXT,
    owner_name TEXT NOT NULL DEFAULT '',
    deadline TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    project_id TEXT,
    meeting_id TEXT,
    document_id TEXT,
    excerpt TEXT NOT NULL DEFAULT '',
    excerpt_start INTEGER,
    excerpt_end INTEGER,
    origin TEXT NOT NULL DEFAULT 'extracted',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX ix_actions_company ON action_items(company_id, status);

CREATE TABLE memories (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'institutional_knowledge',
    date TEXT,
    department TEXT NOT NULL DEFAULT '',
    employee_ids TEXT NOT NULL DEFAULT '[]',
    project_ids TEXT NOT NULL DEFAULT '[]',
    document_ids TEXT NOT NULL DEFAULT '[]',
    confidence TEXT NOT NULL DEFAULT 'medium',
    visibility TEXT NOT NULL DEFAULT 'company',
    archived INTEGER NOT NULL DEFAULT 0,
    origin TEXT NOT NULL DEFAULT 'user',
    created_by TEXT,
    created_at TEXT NOT NULL,
    last_updated TEXT NOT NULL
);
CREATE INDEX ix_memories_company ON memories(company_id, archived);

CREATE TABLE memory_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id TEXT NOT NULL,
    memory_id TEXT NOT NULL,
    action TEXT NOT NULL,
    changed_by TEXT,
    changed_at TEXT NOT NULL,
    before_state TEXT,
    after_state TEXT
);

CREATE TABLE insights (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    type TEXT NOT NULL,
    title TEXT NOT NULL,
    explanation TEXT NOT NULL DEFAULT '',
    severity TEXT NOT NULL DEFAULT 'medium',
    evidence TEXT NOT NULL DEFAULT '[]',
    document_ids TEXT NOT NULL DEFAULT '[]',
    record_refs TEXT NOT NULL DEFAULT '[]',
    question TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    fingerprint TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status_by TEXT,
    UNIQUE (company_id, fingerprint)
);

-- ------------------------------------------------------------------ data sources
CREATE TABLE data_sources (
    company_id TEXT NOT NULL,
    key TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_connected',
    sync_frequency TEXT NOT NULL DEFAULT 'manual',
    last_sync_at TEXT,
    categories TEXT NOT NULL DEFAULT '[]',
    permission_mode TEXT NOT NULL DEFAULT 'company',
    config TEXT NOT NULL DEFAULT '{}',
    updated_by TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (company_id, key)
);

CREATE TABLE sync_runs (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    source_key TEXT NOT NULL,
    simulated INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'running',
    items_found INTEGER NOT NULL DEFAULT 0,
    items_ingested INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    details TEXT NOT NULL DEFAULT '{}',
    triggered_by TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT
);
CREATE INDEX ix_sync_runs_source ON sync_runs(company_id, source_key);

-- ------------------------------------------------------------------ answers
CREATE TABLE conversations (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX ix_conversations_user ON conversations(company_id, user_id);

CREATE TABLE messages (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    payload TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_messages_conversation ON messages(conversation_id, created_at);

-- ------------------------------------------------------------------ governance
CREATE TABLE api_tokens (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    name TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    prefix TEXT NOT NULL,
    created_by TEXT,
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    revoked_at TEXT
);

CREATE TABLE notifications (
    id TEXT PRIMARY KEY,
    company_id TEXT NOT NULL,
    user_id TEXT,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL DEFAULT '',
    document_id TEXT,
    document_ids TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE INDEX ix_notifications_company ON notifications(company_id, created_at);

CREATE TABLE notification_reads (
    company_id TEXT NOT NULL,
    notification_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    read_at TEXT NOT NULL,
    PRIMARY KEY (notification_id, user_id)
);

CREATE TABLE activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    actor_id TEXT,
    record_type TEXT,
    record_id TEXT,
    document_id TEXT,
    department TEXT NOT NULL DEFAULT '',
    audience TEXT NOT NULL DEFAULT 'all',
    simulated INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX ix_activity_company ON activity(company_id, created_at);

CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id TEXT NOT NULL,
    at TEXT NOT NULL,
    actor_id TEXT,
    actor_name TEXT NOT NULL DEFAULT '',
    actor_role TEXT NOT NULL DEFAULT '',
    via TEXT NOT NULL DEFAULT 'session',
    action TEXT NOT NULL,
    target_type TEXT NOT NULL DEFAULT '',
    target_id TEXT NOT NULL DEFAULT '',
    outcome TEXT NOT NULL DEFAULT 'ok',
    detail TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX ix_audit_company ON audit_log(company_id, at);

-- The audit log is append-only: rows can be inserted but never changed or removed.
CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;
CREATE TRIGGER audit_log_no_delete BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;
"""
