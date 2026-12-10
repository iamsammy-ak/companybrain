"""Request and response models of the HTTP API (also the source of ``/openapi.json``).

Routers return plain dictionaries from the service layer; these models describe and validate them. Shapes that are
deliberately open (the answer trace, per-type record summaries, pipeline stage counts) are typed as dictionaries
and documented in ``docs/API.md``.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------------------------- common
class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class Ok(BaseModel):
    ok: bool = True


class IdName(BaseModel):
    id: str
    name: str


class IdTitle(BaseModel):
    id: str
    title: str


class PersonRef(BaseModel):
    id: str
    name: str
    title: str = ""
    department: str = ""


class ValueCount(BaseModel):
    value: str
    count: int
    label: str | None = None


class RecordRef(BaseModel):
    type: str
    id: str
    title: str


# ---------------------------------------------------------------------------------------------- auth, system
class DemoUser(BaseModel):
    id: str
    name: str
    email: str
    title: str
    department: str
    role: str
    role_label: str
    is_executive: bool
    description: str


class LoginRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=80)


class CompanyOut(BaseModel):
    id: str
    name: str
    description: str = ""
    is_demo: bool = False
    role: str = ""
    active: bool = False
    created_at: str | None = None


class CompanyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)


class CompanySwitch(BaseModel):
    company_id: str


class ModelStatus(BaseModel):
    connected: bool
    provider: str | None = None
    model: str | None = None
    label: str


class SemanticStatus(BaseModel):
    active: bool
    installed: bool
    model: str
    reason: str
    how_to_enable: str


class EngineStatus(BaseModel):
    retrieval: str
    retrieval_label: str
    semantic: SemanticStatus
    answer: str
    answer_label: str
    model: ModelStatus
    version: str


class Permissions(BaseModel):
    is_admin: bool
    can_manage_sources: bool
    can_upload: bool
    can_import_records: bool
    can_edit_memories: bool


class MeUser(BaseModel):
    id: str
    account_id: str
    name: str
    email: str
    title: str
    department: str
    role: str
    role_label: str
    is_executive: bool


class Me(BaseModel):
    user: MeUser
    company: CompanyOut
    companies: list[CompanyOut]
    permissions: Permissions
    engine: EngineStatus


class SystemStatus(BaseModel):
    status: str
    version: str
    engine: EngineStatus
    pipeline: dict[str, Any]
    counts: dict[str, int]
    reference_date: str
    today: str
    demo_notice: str


class MetaOption(BaseModel):
    value: str
    label: str


class MetaOptions(BaseModel):
    doc_types: list[MetaOption]
    departments: list[str]
    visibilities: list[MetaOption]
    roles: list[MetaOption]
    memory_categories: list[MetaOption]
    meeting_types: list[MetaOption]
    insight_types: list[MetaOption]
    entity_types: list[MetaOption]
    relation_types: list[MetaOption]
    decision_statuses: list[str]
    action_statuses: list[str]
    allowed_extensions: list[str]
    max_upload_mb: int
    pipeline_stages: list[dict[str, Any]]


# ---------------------------------------------------------------------------------------------- documents
class PersonMini(BaseModel):
    id: str
    name: str


class DocumentOut(BaseModel):
    id: str
    title: str
    filename: str
    ext: str
    mime: str
    size: int
    doc_type: str
    doc_type_label: str
    department: str
    owner: PersonMini | None = None
    uploaded_by: PersonMini | None = None
    visibility: str
    status: str
    error: str | None = None
    error_stage: str | None = None
    version: int
    version_group: str | None = None
    supersedes_id: str | None = None
    superseded_by: str | None = None
    superseded_by_title: str | None = None
    is_current: bool
    duplicate_of: str | None = None
    source: str
    source_label: str
    simulated: bool
    project_id: str | None = None
    summary: str
    summary_engine: str
    keywords: list[str]
    n_chars: int
    n_chunks: int
    n_pages: int
    doc_date: str | None = None
    effective_date: str | None = None
    expiry_date: str | None = None
    created_at: str
    updated_at: str
    indexed_at: str | None = None


class DocumentList(BaseModel):
    items: list[DocumentOut]
    total: int
    page: int
    page_size: int
    facets: dict[str, list[ValueCount]]


class StageView(BaseModel):
    stage: int
    key: str
    name: str
    description: str
    status: str
    started_at: str | None = None
    duration_ms: int | None = None
    counts: dict[str, Any]
    message: str | None = None


class JobView(BaseModel):
    job_id: str
    document_id: str
    kind: str
    status: str
    error: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    progress: float
    current_stage: int | None = None
    stages: list[StageView]
    title: str | None = None
    filename: str | None = None
    document_status: str | None = None
    duplicate_of: str | None = None


class DocumentAccess(BaseModel):
    visibility: str
    departments: list[str]
    users: list[PersonMini]
    roles: list[str]
    can_manage: bool
    method: str


class ImportantDate(BaseModel):
    date: str
    label: str
    sentence: str
    start: int
    end: int


class TextSpan(BaseModel):
    text: str
    start: int | None = None
    end: int | None = None


class DocumentVersion(BaseModel):
    id: str
    title: str
    version: int
    is_current: bool
    created_at: str
    status: str
    current: bool


class DocumentDecision(BaseModel):
    id: str
    title: str
    date: str | None = None
    status: str
    owner_id: str | None = None
    excerpt: str
    excerpt_start: int | None = None
    excerpt_end: int | None = None


class DocumentDetail(DocumentOut):
    access: DocumentAccess
    important_dates: list[ImportantDate]
    people: list[dict[str, Any]]
    organisations: list[dict[str, Any]]
    unlinked_mentions: list[dict[str, Any]]
    amounts: list[str]
    decision_sentences: list[TextSpan]
    methods: dict[str, str]
    versions: list[DocumentVersion]
    processing: JobView | None = None
    project: IdName | None = None
    meeting: dict[str, Any] | None = None
    decisions: list[DocumentDecision]
    duplicate_of_title: str | None = None


class UploadResult(BaseModel):
    filename: str
    accepted: bool
    document_id: str | None = None
    job_id: str | None = None
    status: str
    error: str | None = None
    duplicate_of: str | None = None


class UploadResponse(BaseModel):
    results: list[UploadResult]
    accepted: int
    rejected: int


class PageRange(BaseModel):
    page: int
    start: int
    end: int


class ChunkRange(BaseModel):
    id: int
    ord: int
    start: int
    end: int
    page: int | None = None
    section: str | None = None


class DocumentText(BaseModel):
    document_id: str
    title: str
    text: str
    pages: list[PageRange]
    page_unit: str
    chunks: list[ChunkRange]


class TextMatch(BaseModel):
    start: int
    end: int
    page: int | None = None
    snippet: str
    snippet_offset: int


class DocumentSearch(BaseModel):
    document_id: str
    query: str
    total: int
    matches: list[TextMatch]


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    doc_type: str | None = None
    department: str | None = None
    owner_id: str | None = None


class AccessUpdate(BaseModel):
    visibility: str
    departments: list[str] = Field(default_factory=list)
    users: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)


class DeleteResult(BaseModel):
    deleted: bool
    document_id: str
    reindexed: bool


# ---------------------------------------------------------------------------------------------- ask
class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    conversation_id: str | None = None


class Confidence(BaseModel):
    score: float
    label: str
    basis: str


class Citation(BaseModel):
    n: int
    kind: str
    document_id: str | None = None
    title: str
    doc_type: str
    doc_type_label: str
    department: str
    owner: PersonMini | None = None
    date: str | None = None
    version: int | None = None
    superseded: bool
    superseded_by: IdTitle | None = None
    source: str
    source_label: str
    simulated: bool
    chunk_id: int | None = None
    page: int | None = None
    page_unit: str | None = None
    section: str | None = None
    excerpt: str
    highlights: list[list[int]]
    quote: str
    char_start: int | None = None
    char_end: int | None = None
    url: str | None = None
    record: RecordRef | None = None


class RelatedDecision(BaseModel):
    id: str
    title: str
    date: str | None = None


class RelatedOrganisation(BaseModel):
    id: str
    type: str
    name: str


class Related(BaseModel):
    people: list[PersonRef]
    projects: list[IdName]
    decisions: list[RelatedDecision]
    meetings: list[RelatedDecision]
    organisations: list[RelatedOrganisation]
    documents: list[IdTitle]


class AnswerEngine(BaseModel):
    answer: str
    answer_label: str
    retrieval: str
    retrieval_label: str
    model: ModelStatus


class TraceStep(BaseModel):
    key: str
    title: str
    detail: str
    count: int


class Trace(BaseModel):
    understanding: dict[str, Any]
    retrieval: dict[str, Any]
    permission: dict[str, Any]
    answer: dict[str, Any]
    steps: list[TraceStep]
    timing_ms: int


class AskedBy(BaseModel):
    id: str
    name: str
    role: str


class Answer(BaseModel):
    question: str
    answer: str
    abstained: bool
    tier: str = "direct"
    question_type: str
    confidence: Confidence
    citations: list[Citation]
    related: Related
    engine: AnswerEngine
    trace: Trace
    follow_ups: list[str]
    conversation_id: str | None = None
    message_id: str | None = None
    asked_by: AskedBy
    created_at: str


class Suggestions(BaseModel):
    questions: list[str]


class ConversationSummary(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    questions: int


class ConversationMessage(BaseModel):
    id: str
    role: str
    content: str
    answer: Answer | None = None
    created_at: str


class Conversation(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    messages: list[ConversationMessage]


# ---------------------------------------------------------------------------------------------- search, explorer
class SearchItem(BaseModel):
    type: str
    id: str
    title: str
    subtitle: str
    snippet: str
    url: str | None = None


class SearchGroup(BaseModel):
    type: str
    label: str
    count: int
    items: list[SearchItem]


class SearchResults(BaseModel):
    query: str
    total: int
    groups: list[SearchGroup]


class ExplorerItem(BaseModel):
    type: str
    type_label: str
    id: str
    title: str
    snippet: str
    department: str
    date: str | None = None
    source: str
    simulated: bool
    badge: str
    url: str | None = None
    people: list[PersonMini]
    projects: list[IdName]


class ExplorerResults(BaseModel):
    query: str
    total: int
    page: int
    page_size: int
    facets: dict[str, list[ValueCount]]
    items: list[ExplorerItem]


# ---------------------------------------------------------------------------------------------- graph
class GraphNode(BaseModel):
    id: str
    type: str
    type_label: str
    ref_id: str
    label: str
    department: str
    subtitle: str
    degree: int


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    type: str
    label: str
    evidence_count: int
    has_evidence: bool
    origin: str
    confidence: float


class TypeCount(BaseModel):
    type: str
    label: str
    count: int


class GraphStats(BaseModel):
    nodes: int
    edges: int
    evidence_backed_edges: int
    by_type: list[TypeCount]
    by_relation: list[TypeCount]


class GraphOut(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    stats: GraphStats
    focus: str | None = None
    depth: int | None = None
    matches: list[str]
    truncated: bool


class GraphNeighbour(BaseModel):
    id: str
    type: str
    label: str
    ref_id: str
    relation: str
    direction: str


class GraphEvidence(BaseModel):
    document_id: str
    document_title: str
    quote: str
    start: int | None = None
    end: int | None = None
    chunk_id: int | None = None
    confidence: float | None = None
    url: str


class GraphOther(BaseModel):
    id: str
    type: str
    label: str
    ref_id: str


class GraphEdgeDetail(BaseModel):
    id: str
    type: str
    label: str
    direction: str
    other: GraphOther
    origin: str
    evidence_count: int
    evidence: list[GraphEvidence]


class GraphRelated(BaseModel):
    documents: list[GraphNeighbour]
    people: list[GraphNeighbour]
    projects: list[GraphNeighbour]
    decisions: list[GraphNeighbour]
    meetings: list[GraphNeighbour]
    suppliers: list[GraphNeighbour]
    customers: list[GraphNeighbour]
    contracts: list[GraphNeighbour]
    departments: list[GraphNeighbour]
    processes: list[GraphNeighbour]


class GraphNodeDetail(BaseModel):
    node: GraphNode
    record: dict[str, Any]
    related: GraphRelated
    edges: list[GraphEdgeDetail]


class GraphSearchHit(BaseModel):
    id: str
    type: str
    type_label: str
    label: str
    ref_id: str


# ---------------------------------------------------------------------------------------------- memory
class MemorySource(BaseModel):
    id: str
    title: str
    doc_type: str
    superseded: bool


class MemoryOut(BaseModel):
    id: str
    title: str
    description: str
    category: str
    category_label: str
    date: str | None = None
    department: str
    employees: list[PersonRef]
    projects: list[IdName]
    sources: list[MemorySource]
    confidence: str
    visibility: str
    archived: bool
    origin: str
    created_by: PersonRef | None = None
    created_at: str
    last_updated: str
    can_edit: bool


class MemoryCategoryCount(BaseModel):
    category: str
    label: str
    count: int


class MemoryList(BaseModel):
    items: list[MemoryOut]
    total: int
    categories: list[MemoryCategoryCount]
    archived_count: int


class MemoryCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=6000)
    category: str = "institutional_knowledge"
    date: str | None = None
    department: str | None = None
    employee_ids: list[str] = Field(default_factory=list)
    project_ids: list[str] = Field(default_factory=list)
    document_ids: list[str] = Field(default_factory=list)
    confidence: str = "medium"
    visibility: str = "company"


class MemoryUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=6000)
    category: str | None = None
    date: str | None = None
    department: str | None = None
    employee_ids: list[str] | None = None
    project_ids: list[str] | None = None
    document_ids: list[str] | None = None
    confidence: str | None = None
    visibility: str | None = None


class MemoryHistoryEntry(BaseModel):
    id: int
    action: str
    changed_by: PersonRef | None = None
    changed_at: str
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None


# ---------------------------------------------------------------------------------------------- people
class ProjectRole(BaseModel):
    id: str
    name: str
    role: str
    status: str | None = None
    health: str | None = None


class PersonOut(BaseModel):
    id: str
    name: str
    email: str
    title: str
    department: str
    role: str
    role_label: str
    manager_id: str | None = None
    is_executive: bool
    expertise: list[str]
    responsibilities: str
    location: str
    active: bool
    can_sign_in: bool
    projects: list[ProjectRole] = Field(default_factory=list)
    documents_authored: int = 0


class DepartmentOut(BaseModel):
    id: str
    name: str
    head_id: str | None = None
    head_name: str
    headcount: int
    description: str
    listed: int


class PeopleList(BaseModel):
    items: list[PersonOut]
    total: int
    departments: list[DepartmentOut]


class PersonProfile(PersonOut):
    manager: dict[str, Any] | None = None
    reports: list[dict[str, Any]]
    documents: list[dict[str, Any]]
    meetings: list[dict[str, Any]]
    decisions: list[dict[str, Any]]
    action_items: list[dict[str, Any]]
    knowledge_contributions: list[dict[str, Any]]
    counts: dict[str, int]


class ExpertiseEvidenceQuote(BaseModel):
    document_id: str
    document_title: str
    quote: str | None = None
    start: int | None = None
    end: int | None = None


class ExpertiseEvidence(BaseModel):
    kind: str
    label: str
    text: str
    weight: float
    record: RecordRef
    evidence: ExpertiseEvidenceQuote | None = None
    date: str | None = None


class ExpertiseResult(BaseModel):
    person: PersonOut
    score: float
    evidence: list[ExpertiseEvidence]
    evidence_count: int


class ExpertiseResults(BaseModel):
    query: str
    results: list[ExpertiseResult]
    method: str


# ---------------------------------------------------------------------------------------------- projects, directory
class ProjectOut(BaseModel):
    id: str
    name: str
    department: str
    lead: PersonRef | None = None
    sponsor: PersonRef | None = None
    status: str
    status_label: str
    health: str
    health_label: str
    summary: str
    description: str
    budget_eur: float | None = None
    start_date: str | None = None
    target_date: str | None = None
    last_update: str | None = None
    days_since_update: int | None = None
    stale: bool
    source: str
    counts: dict[str, int]


class ProjectList(BaseModel):
    items: list[ProjectOut]
    total: int
    active: int


class ProjectDetail(ProjectOut):
    members: list[PersonRef]
    suppliers: list[IdName]
    customers: list[IdName]
    documents: list[dict[str, Any]]
    meetings: list[dict[str, Any]]
    decisions: list[dict[str, Any]]
    action_items: list[dict[str, Any]]
    memories: list[dict[str, Any]]
    timeline: list[dict[str, Any]]


class ContractOut(BaseModel):
    id: str
    title: str
    contract_type: str
    counterparty: dict[str, Any] | None = None
    document_id: str | None = None
    owner: PersonRef | None = None
    start_date: str | None = None
    end_date: str | None = None
    days_to_expiry: int | None = None
    expiring_soon: bool
    payment_terms: str | None = None
    notice_days: int | None = None
    status: str


class SupplierOut(BaseModel):
    id: str
    name: str
    country: str
    supplies: str
    status: str
    notes: str
    source: str
    contracts: list[ContractOut]
    documents: int | list[dict[str, Any]]
    projects: list[IdName] = Field(default_factory=list)


class CustomerOut(BaseModel):
    id: str
    name: str
    city: str
    country: str
    segment: str
    revenue_share: float | None = None
    account_manager: PersonRef | None = None
    notes: str
    source: str
    documents: int | list[dict[str, Any]]
    projects: list[IdName] = Field(default_factory=list)


class ProcessOut(BaseModel):
    id: str
    name: str
    department: str
    owner: PersonRef | None = None
    description: str
    document: IdTitle | None = None


# ---------------------------------------------------------------------------------------------- meetings, decisions
class SourceExcerpt(BaseModel):
    document_id: str
    document_title: str
    excerpt: str
    start: int | None = None
    end: int | None = None
    url: str


class MeetingRef(BaseModel):
    id: str
    title: str
    date: str | None = None


class Alternative(BaseModel):
    label: str
    name: str
    outcome: str
    reason: str
    entity_id: str | None = None


class DecisionOut(BaseModel):
    id: str
    title: str
    description: str
    date: str | None = None
    department: str
    status: str
    owner: PersonRef | None = None
    has_owner: bool
    decided_by: list[PersonRef]
    project: IdName | None = None
    meeting: MeetingRef | None = None
    affects: list[str]
    origin: str
    source: SourceExcerpt | None = None
    updated_at: str
    rationale: str | None = None
    alternatives: list[Alternative] | None = None


class MonthCount(BaseModel):
    month: str
    count: int


class DecisionList(BaseModel):
    items: list[DecisionOut]
    total: int
    without_owner: int
    by_month: list[MonthCount]


class DecisionUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    rationale: str | None = Field(default=None, max_length=4000)
    owner_id: str | None = None
    status: str | None = None
    date: str | None = None
    project_id: str | None = None


class ActionItemOut(BaseModel):
    id: str
    text: str
    owner: PersonRef | None = None
    owner_name: str
    deadline: str | None = None
    status: str
    overdue: bool
    project: IdName | None = None
    meeting: MeetingRef | None = None
    origin: str
    source: SourceExcerpt | None = None
    updated_at: str


class ActionItemList(BaseModel):
    items: list[ActionItemOut]
    total: int
    counts: dict[str, int]


class ActionItemUpdate(BaseModel):
    text: str | None = Field(default=None, max_length=1000)
    owner_id: str | None = None
    deadline: str | None = None
    status: str | None = None


class MeetingOut(BaseModel):
    id: str
    title: str
    date: str | None = None
    department: str
    meeting_type: str
    meeting_type_label: str
    chair: PersonRef | None = None
    document_id: str | None = None
    summary: str
    origin: str
    counts: dict[str, int]
    projects: list[IdName]


class MeetingList(BaseModel):
    items: list[MeetingOut]
    total: int


class Participant(BaseModel):
    employee_id: str | None = None
    name: str
    title: str
    department: str
    matched: bool
    note: str
    sources: list[str]


class Topic(BaseModel):
    title: str
    start: int | None = None
    end: int | None = None
    url: str | None = None


class ExcerptLink(BaseModel):
    text: str
    start: int | None = None
    end: int | None = None
    url: str | None = None


class MeetingReport(MeetingOut):
    transcript: dict[str, Any] | None = None
    participants: list[Participant]
    topics: list[Topic]
    decisions: list[DecisionOut]
    action_items: list[ActionItemOut]
    risks: list[ExcerptLink]
    follow_ups: list[ExcerptLink]
    methods: dict[str, str]
    summary_engine: str


class MeetingUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    date: str | None = None
    department: str | None = None


class TranscriptText(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=20, max_length=400_000)
    visibility: str | None = None
    departments: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------------------------- insights
class InsightOut(BaseModel):
    id: str
    type: str
    type_label: str
    title: str
    explanation: str
    severity: str
    status: str
    evidence: list[dict[str, Any]]
    record_refs: list[dict[str, Any]]
    question: str
    created_at: str
    updated_at: str


class InsightList(BaseModel):
    items: list[InsightOut]
    counts: dict[str, int]
    types: list[TypeCount]


class RefreshResult(BaseModel):
    created: int
    updated: int
    removed: int
    total: int


# ---------------------------------------------------------------------------------------------- home
class ChangeLine(BaseModel):
    kind: str
    count: int
    text: str
    items: list[RecordRef]
    link: str


class ChangeWindow(BaseModel):
    days: int
    since: str
    lines: list[ChangeLine]


class WhatChanged(BaseModel):
    engine: str
    engine_label: str
    week: ChangeWindow
    month: ChangeWindow


class ActivityOut(BaseModel):
    id: int
    kind: str
    title: str
    summary: str
    actor: PersonMini | None = None
    record_type: str | None = None
    record_id: str | None = None
    department: str
    simulated: bool
    created_at: str
    link: str | None = None


class HomeDecision(BaseModel):
    id: str
    title: str
    date: str | None = None
    department: str
    owner: PersonRef | None = None


class Home(BaseModel):
    company: dict[str, Any]
    counters: dict[str, int]
    counter_notes: dict[str, str]
    recent_decisions: list[HomeDecision]
    activity: list[ActivityOut]
    what_changed: WhatChanged
    insights: list[InsightOut]
    reference_date: str
    today: str


# ---------------------------------------------------------------------------------------------- notifications
class NotificationOut(BaseModel):
    id: str
    kind: str
    title: str
    body: str
    link: str
    created_at: str
    read: bool


class NotificationList(BaseModel):
    items: list[NotificationOut]
    unread: int


class MarkedRead(BaseModel):
    marked: int


# ---------------------------------------------------------------------------------------------- data sources
class SyncRun(BaseModel):
    id: str
    source_key: str
    simulated: bool
    status: str
    items_found: int
    items_ingested: int
    message: str
    details: dict[str, Any]
    started_at: str
    finished_at: str | None = None


class DataSource(BaseModel):
    key: str
    name: str
    category: str
    category_label: str
    description: str
    lettermark: str
    colour: str
    status: str
    status_label: str
    kind: str
    real_available: bool
    simulator_available: bool
    simulated: bool
    auth: str
    requirements: list[str]
    production_path: str
    sync_frequency: str
    sync_note: str
    last_sync_at: str | None = None
    data_categories: list[str]
    available_categories: list[str]
    permission_mode: str
    permission_modes: list[MetaOption]
    settings: dict[str, Any]
    simulated_documents: int
    last_run: SyncRun | None = None
    can_manage: bool


class DataSourceList(BaseModel):
    items: list[DataSource]
    counts: dict[str, int]
    sync_note: str
    categories: list[dict[str, str]]
    frequencies: list[str]


class ConnectRequest(BaseModel):
    url: str | None = Field(default=None, max_length=2000)


class ConnectResult(BaseModel):
    connected: bool
    status: str
    message: str
    missing: list[str]
    source: DataSource


class SourceSettings(BaseModel):
    sync_frequency: str | None = None
    permission_mode: str | None = None
    categories: list[str] | None = None


class QueuedDocument(BaseModel):
    document_id: str
    job_id: str
    title: str


class SyncResult(BaseModel):
    run: SyncRun
    documents: list[QueuedDocument]
    source: DataSource


class RemoveDataResult(BaseModel):
    removed_documents: int
    source: DataSource


class ImportField(BaseModel):
    name: str
    label: str
    required: bool


class CsvPreview(BaseModel):
    target: str
    target_label: str
    columns: list[str]
    row_count: int
    sample_rows: list[dict[str, str]]
    fields: list[ImportField]
    suggested_mapping: dict[str, str | None]


class ImportResult(BaseModel):
    target: str
    created: int
    updated: int
    skipped: int
    errors: list[dict[str, Any]]
    run_id: str


class RestPullRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    target: str = "documents"
    items_path: str | None = Field(default=None, max_length=200)
    title_field: str | None = Field(default=None, max_length=80)
    text_field: str | None = Field(default=None, max_length=80)
    mapping: dict[str, str | None] | None = None


class RestPullResult(BaseModel):
    target: str
    items_found: int
    run_id: str
    documents: list[QueuedDocument]
    created: int
    updated: int
    skipped: int
    errors: list[dict[str, Any]]
    message: str


# ---------------------------------------------------------------------------------------------- administration
class AdminUser(BaseModel):
    id: str
    name: str
    email: str
    title: str
    department: str
    role: str
    role_label: str
    is_executive: bool
    can_sign_in: bool
    active: bool
    source: str


class AdminUserList(BaseModel):
    items: list[AdminUser]
    roles: list[MetaOption]
    departments: list[str]


class AdminUserUpdate(BaseModel):
    role: str | None = None
    department: str | None = None
    is_executive: bool | None = None
    can_sign_in: bool | None = None
    active: bool | None = None


class AccessLevel(BaseModel):
    visibility: str
    description: str
    documents: int


class DefaultPolicy(BaseModel):
    doc_type: str
    doc_type_label: str
    visibility: str
    departments: list[str]
    is_default: bool


class AccessPolicies(BaseModel):
    levels: list[AccessLevel]
    rules: list[str]
    default_policies: list[DefaultPolicy]
    note: str


class AccessPolicyUpdate(BaseModel):
    visibility: str
    departments: list[str] = Field(default_factory=list)


class ApiToken(BaseModel):
    id: str
    name: str
    prefix: str
    created_at: str
    last_used_at: str | None = None
    revoked_at: str | None = None
    active: bool


class ApiTokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class ApiTokenCreated(ApiToken):
    token: str
    note: str


class AuditEntry(BaseModel):
    id: int
    company_id: str
    at: str
    actor_id: str | None = None
    actor_name: str
    actor_role: str
    via: str
    action: str
    target_type: str
    target_id: str
    outcome: str
    detail: dict[str, Any]


class AuditList(BaseModel):
    items: list[AuditEntry]
    total: int
    page: int
    page_size: int
    actions: list[str]


class ProviderInfo(BaseModel):
    id: str
    name: str
    needs_key: bool
    configured: bool
    key_hint: str | None = None
    key_source: str | None = None
    base_url: str | None = None
    base_url_editable: bool


class ModelSettings(BaseModel):
    connected: bool
    provider: str | None = None
    model: str | None = None
    label: str
    providers: list[ProviderInfo]
    note: str


class ModelSettingsUpdate(BaseModel):
    provider: str
    model: str = Field(min_length=1, max_length=200)
    api_key: str | None = Field(default=None, max_length=400)
    base_url: str | None = Field(default=None, max_length=400)


class ModelTest(BaseModel):
    ok: bool
    message: str
    latency_ms: int


class ReindexResult(BaseModel):
    documents: int
    jobs: int
    engine: str
    message: str


class ResetResult(BaseModel):
    reset: bool
    reference_date: str
    documents: int
    message: str


# ---------------------------------------------------------------------------------------------- external API
class ExternalHealth(BaseModel):
    status: str
    version: str
    engine: dict[str, Any]


class ExternalAsk(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    on_behalf_of: str = Field(default="", max_length=200)
