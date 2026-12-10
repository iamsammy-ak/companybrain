// Small, typed payloads for tests. They use the generated API types, so a change in the backend
// contract that the UI depends on shows up here as a type error.
import type {
  Answer,
  ApiTokenCreated,
  Citation,
  DataSource,
  DataSourceList,
  DocumentList,
  DocumentOut,
  EngineStatus,
  ExpertiseResults,
  GraphNodeDetail,
  GraphOut,
  Home,
  InsightList,
  InsightOut,
  JobView,
  Me,
  MeetingReport,
  MemoryList,
  MemoryOut,
  MetaOptions,
  ModelSettings,
  PeopleList,
  StageView,
} from '../api/types'

export const engine: EngineStatus = {
  retrieval: 'keyword',
  retrieval_label: 'Keyword retrieval (BM25 + metadata + knowledge-graph expansion)',
  semantic: { active: false, installed: false, model: 'BAAI/bge-small-en-v1.5', reason: 'The semantic extra is not installed.', how_to_enable: 'pip install "companybrain[semantic]"' },
  answer: 'extractive',
  answer_label: 'Extractive answer: no language model connected',
  model: { connected: false, provider: null, model: null, label: 'Deterministic engine: no language model connected' },
  version: '0.1.0',
}

export const me: Me = {
  user: { id: 'emp_marco_bellini', account_id: 'emp_marco_bellini', name: 'Marco Bellini', email: 'marco.bellini@novatech.example', title: 'IT Systems Administrator', department: 'Operations', role: 'administrator', role_label: 'Administrator', is_executive: false },
  company: { id: 'novatech', name: 'NovaTech Solutions', description: 'Fictional demo company', is_demo: true, role: 'administrator', active: true },
  companies: [{ id: 'novatech', name: 'NovaTech Solutions', description: 'Fictional demo company', is_demo: true, role: 'administrator', active: true }],
  permissions: { is_admin: true, can_manage_sources: true, can_upload: true, can_import_records: true, can_edit_memories: true },
  engine,
}

export const employee: Me = {
  ...me,
  user: { id: 'emp_tom_becker', account_id: 'emp_tom_becker', name: 'Tom Becker', email: 'tom.becker@novatech.example', title: 'Software Engineer', department: 'Engineering', role: 'employee', role_label: 'Employee', is_executive: false },
  company: { ...me.company, role: 'employee' },
  permissions: { is_admin: false, can_manage_sources: false, can_upload: true, can_import_records: false, can_edit_memories: true },
}

export const meta: MetaOptions = {
  doc_types: [
    { value: 'policy', label: 'Policy' },
    { value: 'contract', label: 'Contract' },
  ],
  departments: ['Engineering', 'Finance', 'HR', 'Operations', 'Procurement', 'Sales'],
  visibilities: [
    { value: 'company', label: 'Company-wide' },
    { value: 'department', label: 'Department' },
    { value: 'restricted', label: 'Restricted' },
    { value: 'confidential', label: 'Confidential' },
  ],
  roles: [
    { value: 'administrator', label: 'Administrator' },
    { value: 'department_head', label: 'Department Head' },
    { value: 'manager', label: 'Manager' },
    { value: 'employee', label: 'Employee' },
  ],
  memory_categories: [
    { value: 'decision', label: 'Business decision' },
    { value: 'lesson_learned', label: 'Lesson learned' },
    { value: 'institutional_knowledge', label: 'Institutional knowledge' },
  ],
  meeting_types: [{ value: 'finance_review', label: 'Finance review' }],
  insight_types: [{ value: 'conflicting_terms', label: 'Conflicting terms between documents' }],
  entity_types: [
    { value: 'employee', label: 'Employee' },
    { value: 'project', label: 'Project' },
    { value: 'supplier', label: 'Supplier' },
    { value: 'document', label: 'Document' },
  ],
  relation_types: [{ value: 'MANAGES', label: 'manages' }],
  decision_statuses: ['decided', 'in_progress', 'done', 'superseded', 'cancelled'],
  action_statuses: ['open', 'done', 'cancelled'],
  allowed_extensions: ['.pdf', '.docx', '.xlsx', '.csv', '.txt', '.md', '.pptx'],
  max_upload_mb: 25,
  pipeline_stages: [],
}

/* ---------------------------------------------------------------- Answers */

export function citation(n: number, overrides: Partial<Citation> = {}): Citation {
  return {
    n,
    kind: 'document',
    document_id: 'doc_remote_working_policy_v2',
    title: 'Remote Working Policy v2',
    doc_type: 'policy',
    doc_type_label: 'Policy',
    department: 'HR',
    owner: { id: 'emp_hannah_vogel', name: 'Hannah Vogel' },
    date: '2026-07-25',
    version: 2,
    superseded: false,
    superseded_by: null,
    source: 'seed',
    source_label: 'Demo data',
    simulated: false,
    chunk_id: 48,
    page: null,
    page_unit: null,
    section: 'Remote Working Policy v2',
    excerpt: 'Policy text. Employees may work remotely for up to 3 remote days per week, agreed with their manager. More text.',
    highlights: [[13, 101]],
    quote: 'Employees may work remotely for up to 3 remote days per week, agreed with their manager.',
    char_start: 314,
    char_end: 402,
    url: '/documents/doc_remote_working_policy_v2?start=314&end=402',
    record: null,
    ...overrides,
  }
}

export const answer: Answer = {
  question: 'What is our current remote working policy?',
  answer: 'The current version is **Remote Working Policy v2**. [1]\n- Employees may work remotely for up to 3 remote days per week. [2]\n- Tuesday is the team anchor day in the office. [2][3]',
  abstained: false,
  tier: 'direct',
  question_type: 'policy',
  confidence: { score: 0.9, label: 'high', basis: 'The current version of the best-matching policy document.' },
  citations: [
    citation(1, { excerpt: 'Remote Working Policy v2 is effective from 27 July 2026.', highlights: [[0, 24]], quote: 'Remote Working Policy v2', char_start: 2, char_end: 26, url: '/documents/doc_remote_working_policy_v2?start=2&end=26' }),
    citation(2),
    citation(3, {
      document_id: 'doc_remote_working_policy_v1',
      title: 'Remote Working Policy v1',
      version: 1,
      superseded: true,
      superseded_by: { id: 'doc_remote_working_policy_v2', title: 'Remote Working Policy v2' },
      url: '/documents/doc_remote_working_policy_v1?start=10&end=40',
      excerpt: 'There is no anchor day.',
      highlights: [],
      quote: 'There is no anchor day.',
    }),
  ],
  related: {
    people: [{ id: 'emp_hannah_vogel', name: 'Hannah Vogel', title: 'Head of People', department: 'HR' }],
    projects: [],
    decisions: [],
    meetings: [],
    organisations: [],
    documents: [{ id: 'doc_remote_working_policy_v2', title: 'Remote Working Policy v2' }],
  },
  engine: { answer: 'extractive', answer_label: engine.answer_label, retrieval: 'keyword', retrieval_label: engine.retrieval_label, model: engine.model },
  trace: {
    understanding: { question_type: 'policy', question_type_label: 'Current policy or rule', entities: [], keywords: ['policy', 'remot', 'work'], wants_latest: true },
    retrieval: { engine: 'keyword', searchable_documents: 31, searchable_passages: 94, candidates: 32, passages_kept: 8, documents_kept: 5, evidence_coverage: 1, matched_terms: ['policy'], missing_terms: [], top_passages: [] },
    permission: { applied: true, user: 'Tom Becker', role: 'employee', role_label: 'Employee', department: 'Engineering', searchable_documents: 31, note: 'The index for this question was built only from documents this user may open.' },
    answer: { strategy: 'structured:current_policy', engine: 'extractive', sentences: 3, cited_sentences: 3, dropped_sentences: 0, citations: 3, abstained: false, abstain_reason: null },
    steps: [
      { key: 'understanding', title: 'Understood the question', detail: 'Current policy or rule; entities: none', count: 0 },
      { key: 'retrieval', title: 'Searched the index', detail: '32 candidate passages from 94 searchable passages', count: 32 },
      { key: 'permission', title: 'Applied your permissions', detail: 'Searched only the 31 documents Tom Becker may open', count: 31 },
      { key: 'answer', title: 'Composed the answer', detail: '3 citations checked.', count: 3 },
    ],
    timing_ms: 125,
  },
  follow_ups: ['Who owns this policy?'],
  conversation_id: 'cnv_1',
  message_id: 'msg_1',
  asked_by: { id: 'emp_tom_becker', name: 'Tom Becker', role: 'employee' },
  created_at: '2026-11-26T17:41:55Z',
}

export const abstained: Answer = {
  ...answer,
  question: 'What is the proposed salary review budget?',
  answer: "I couldn't find this in the company knowledge you have access to.",
  abstained: true,
  tier: 'refused',
  confidence: { score: 0, label: 'none', basis: 'No passage you can access matches the question.' },
  citations: [],
  related: { people: [], projects: [], decisions: [], meetings: [], organisations: [], documents: [] },
  trace: {
    ...answer.trace,
    answer: { strategy: 'abstain', engine: 'extractive', sentences: 0, cited_sentences: 0, dropped_sentences: 0, citations: 0, abstained: true, abstain_reason: 'No passage you can access matches the question.' },
    steps: answer.trace.steps.map((s) => (s.key === 'retrieval' || s.key === 'answer' ? { ...s, count: 0 } : s)),
  },
  follow_ups: [],
  conversation_id: 'cnv_2',
  message_id: 'msg_2',
}

/* -------------------------------------------------------------- Documents */

const STAGE_NAMES: [string, string][] = [
  ['source', 'Source connection'],
  ['ingestion', 'Document ingestion'],
  ['extraction', 'Text extraction'],
  ['cleaning', 'Data cleaning'],
  ['classification', 'Classification'],
  ['entities', 'Entity extraction'],
  ['chunking', 'Chunking'],
  ['embedding', 'Embedding generation'],
  ['indexing', 'Indexing'],
  ['graph', 'Knowledge graph creation'],
  ['available', 'Search availability'],
]

/** A job whose first `done` stages are finished; the next one is `current` (running or error). */
export function job(overrides: Partial<JobView> & { done?: number; current?: 'running' | 'error' | null; version?: number } = {}): JobView {
  const { done = 11, current = null, version = 1, ...rest } = overrides
  const stages: StageView[] = STAGE_NAMES.map(([key, name], index) => {
    let status = index < done ? 'done' : index === done && current ? current : 'pending'
    let message: string | null = index < done ? `${name} finished.` : null
    let counts: Record<string, unknown> = {}
    if (key === 'embedding' && index < done) {
      status = 'skipped'
      message = 'Skipped: semantic embeddings not enabled'
    }
    if (key === 'ingestion' && index < done) {
      counts = { sha256: 'abc', version }
      message = version > 1 ? `New version ${version} of "Expense Policy" (version ${version - 1}).` : 'Stored and hashed; no duplicate found.'
    }
    if (status === 'error') message = 'The file could not be read.'
    return { stage: index + 1, key, name, description: `${name} description`, status, started_at: null, duration_ms: index < done ? 12 : null, counts, message }
  })
  const status = current === 'error' ? 'error' : done >= 11 ? 'done' : current === 'running' ? 'running' : 'queued'
  return {
    job_id: 'job_1',
    document_id: 'doc_new',
    kind: 'ingest',
    status,
    error: current === 'error' ? 'The file could not be read.' : null,
    created_at: '2026-11-26T10:00:00Z',
    started_at: '2026-11-26T10:00:00Z',
    finished_at: status === 'done' ? '2026-11-26T10:00:01Z' : null,
    progress: done / 11,
    current_stage: current ? done + 1 : null,
    stages,
    title: 'Expense Policy v2',
    filename: 'expense-policy-v2.docx',
    document_status: status === 'done' ? 'ready' : 'processing',
    duplicate_of: null,
    ...rest,
  }
}

export function duplicateJob(): JobView {
  const base = job({ done: 2, status: 'duplicate', duplicate_of: 'doc_existing', document_status: 'duplicate' })
  return {
    ...base,
    stages: base.stages.map((s) =>
      s.key === 'ingestion'
        ? { ...s, counts: { duplicate_of: 'doc_existing' }, message: 'Duplicate of "Expense Policy v2": the identical file is already in the knowledge base, so it was not indexed again.' }
        : s.stage > 2
          ? { ...s, status: 'skipped', message: 'Not run: the file is a duplicate.' }
          : s,
    ),
  }
}

export function documentRow(overrides: Partial<DocumentOut> = {}): DocumentOut {
  return {
    id: 'doc_remote_working_policy_v2',
    title: 'Remote Working Policy v2',
    filename: 'remote-working-policy-v2.docx',
    ext: '.docx',
    mime: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    size: 37533,
    doc_type: 'policy',
    doc_type_label: 'Policy',
    department: 'HR',
    owner: { id: 'emp_hannah_vogel', name: 'Hannah Vogel' },
    uploaded_by: { id: 'emp_hannah_vogel', name: 'Hannah Vogel' },
    visibility: 'company',
    status: 'ready',
    error: null,
    error_stage: null,
    version: 2,
    version_group: 'doc_remote_working_policy_v1',
    supersedes_id: 'doc_remote_working_policy_v1',
    superseded_by: null,
    superseded_by_title: null,
    is_current: true,
    duplicate_of: null,
    source: 'seed',
    source_label: 'Demo data',
    simulated: false,
    project_id: null,
    summary: 'This policy explains how employees may work remotely.',
    summary_engine: 'extractive',
    keywords: ['remote'],
    n_chars: 1836,
    n_chunks: 4,
    n_pages: 0,
    doc_date: '2026-07-25',
    effective_date: '2026-07-27',
    expiry_date: null,
    created_at: '2026-07-25T13:38:00Z',
    updated_at: '2026-07-25T13:38:00Z',
    indexed_at: '2026-07-25T13:38:00Z',
    ...overrides,
  }
}

export const documents: DocumentList = {
  items: [
    documentRow(),
    documentRow({ id: 'doc_sharepoint_sample', title: 'Facilities Handbook', simulated: true, source: 'simulated:sharepoint', source_label: 'SharePoint (simulated sample content)', version: 1, doc_type_label: 'Guide', doc_type: 'guide' }),
  ],
  total: 2,
  page: 1,
  page_size: 20,
  facets: { doc_type: [{ value: 'policy', count: 1 }], department: [{ value: 'HR', count: 2 }], status: [{ value: 'ready', count: 2 }], visibility: [{ value: 'company', count: 2 }] },
}

/* ------------------------------------------------------------------ Graph */

export const graph: GraphOut = {
  nodes: [
    { id: 'project:prj_alpha', type: 'project', type_label: 'Project', ref_id: 'prj_alpha', label: 'Project Alpha', department: 'Engineering', subtitle: 'in progress', degree: 3 },
    { id: 'employee:emp_emma_lindqvist', type: 'employee', type_label: 'Employee', ref_id: 'emp_emma_lindqvist', label: 'Emma Lindqvist', department: 'Engineering', subtitle: 'Product Manager', degree: 1 },
    { id: 'supplier:sup_helvetia', type: 'supplier', type_label: 'Supplier', ref_id: 'sup_helvetia', label: 'Helvetia Components AG', department: '', subtitle: 'sensor PCB assemblies', degree: 1 },
    { id: 'document:doc_project_alpha_charter', type: 'document', type_label: 'Document', ref_id: 'doc_project_alpha_charter', label: 'Project Alpha Charter', department: 'Engineering', subtitle: 'Charter', degree: 1 },
  ],
  edges: [
    { id: 'e1', source: 'employee:emp_emma_lindqvist', target: 'project:prj_alpha', type: 'MANAGES', label: 'manages', evidence_count: 1, has_evidence: true, origin: 'seed', confidence: 1 },
    { id: 'e2', source: 'project:prj_alpha', target: 'supplier:sup_helvetia', type: 'USES', label: 'uses', evidence_count: 1, has_evidence: true, origin: 'seed', confidence: 1 },
    { id: 'e3', source: 'document:doc_project_alpha_charter', target: 'project:prj_alpha', type: 'MENTIONS', label: 'mentions', evidence_count: 2, has_evidence: true, origin: 'extracted', confidence: 1 },
  ],
  stats: {
    nodes: 4,
    edges: 3,
    evidence_backed_edges: 3,
    by_type: [
      { type: 'employee', label: 'Employee', count: 1 },
      { type: 'project', label: 'Project', count: 1 },
      { type: 'supplier', label: 'Supplier', count: 1 },
      { type: 'document', label: 'Document', count: 1 },
    ],
    by_relation: [{ type: 'MANAGES', label: 'manages', count: 1 }],
  },
  focus: null,
  depth: null,
  matches: [],
  truncated: false,
}

export const graphNode: GraphNodeDetail = {
  node: graph.nodes[0],
  record: { status: 'in_progress', health: 'on_track', summary: 'Next-generation sensor hub.', lead: { id: 'emp_emma_lindqvist', name: 'Emma Lindqvist', title: 'Product Manager' }, url: '/projects/prj_alpha' },
  related: {
    documents: [{ id: 'document:doc_project_alpha_charter', type: 'document', label: 'Project Alpha Charter', ref_id: 'doc_project_alpha_charter', relation: 'mentions', direction: 'in' }],
    people: [{ id: 'employee:emp_emma_lindqvist', type: 'employee', label: 'Emma Lindqvist', ref_id: 'emp_emma_lindqvist', relation: 'manages', direction: 'in' }],
    projects: [],
    decisions: [],
    meetings: [],
    suppliers: [{ id: 'supplier:sup_helvetia', type: 'supplier', label: 'Helvetia Components AG', ref_id: 'sup_helvetia', relation: 'uses', direction: 'out' }],
    customers: [],
    contracts: [],
    departments: [],
    processes: [],
  },
  edges: [
    {
      id: 'e3',
      type: 'MENTIONS',
      label: 'mentions',
      direction: 'in',
      other: { id: 'document:doc_project_alpha_charter', type: 'document', label: 'Project Alpha Charter', ref_id: 'doc_project_alpha_charter' },
      origin: 'extracted',
      evidence_count: 1,
      evidence: [{ document_id: 'doc_project_alpha_charter', document_title: 'Project Alpha Charter', quote: 'Project Alpha delivers the next-generation sensor hub.', start: 40, end: 94, chunk_id: 3, confidence: 1, url: '/documents/doc_project_alpha_charter?start=40&end=94' }],
    },
    {
      id: 'e1',
      type: 'MANAGES',
      label: 'manages',
      direction: 'in',
      other: { id: 'employee:emp_emma_lindqvist', type: 'employee', label: 'Emma Lindqvist', ref_id: 'emp_emma_lindqvist' },
      origin: 'seed',
      evidence_count: 0,
      evidence: [],
    },
  ],
}

/* ----------------------------------------------------------------- Memory */

export function memory(overrides: Partial<MemoryOut> = {}): MemoryOut {
  return {
    id: 'mem_01',
    title: 'Why Helvetia was chosen over Baltic for sensor PCBs',
    description: 'Quality and lead time were weighted above unit price.',
    category: 'decision',
    category_label: 'Business decision',
    date: '2026-07-01',
    department: 'Procurement',
    employees: [{ id: 'emp_luca_ferraro', name: 'Luca Ferraro', title: 'Head of Procurement', department: 'Procurement' }],
    projects: [{ id: 'prj_alpha', name: 'Project Alpha' }],
    sources: [{ id: 'doc_supplier_evaluation_report_sensor_pcb', title: 'Supplier Evaluation Report', doc_type: 'report', superseded: false }],
    confidence: 'high',
    visibility: 'company',
    archived: false,
    origin: 'seed',
    created_by: { id: 'emp_luca_ferraro', name: 'Luca Ferraro', title: 'Head of Procurement', department: 'Procurement' },
    created_at: '2026-07-01T16:00:00Z',
    last_updated: '2026-07-01T16:00:00Z',
    can_edit: true,
    ...overrides,
  }
}

export const memories: MemoryList = {
  items: [memory()],
  total: 1,
  categories: [{ category: 'decision', label: 'Business decision', count: 1 }],
  archived_count: 0,
}

/* --------------------------------------------------------------- Meetings */

export const meeting: MeetingReport = {
  id: 'mtg_monthly_finance_review',
  title: 'Monthly Finance Review - October 2026',
  date: '2026-10-20',
  department: 'Finance',
  meeting_type: 'finance_review',
  meeting_type_label: 'Finance review',
  chair: { id: 'emp_sofia_ricci', name: 'Sofia Ricci', title: 'Chief Financial Officer', department: 'Finance' },
  document_id: 'doc_monthly_finance_review',
  summary: 'Alpine Retail Group has EUR 184,000 of invoices more than 60 days overdue.',
  origin: 'extracted',
  counts: { participants: 2, topics: 1, decisions: 1, action_items: 1, open_action_items: 1, overdue_action_items: 1, risks: 1 },
  projects: [],
  transcript: { id: 'doc_monthly_finance_review', title: 'Monthly Finance Review - October 2026', filename: 'monthly-finance-review.txt' },
  participants: [
    { employee_id: 'emp_sofia_ricci', name: 'Sofia Ricci', title: 'Chief Financial Officer', department: 'Finance', matched: true, note: 'Finance, chair', sources: ['attendee list'] },
    { employee_id: null, name: 'Greta Holm', title: '', department: '', matched: false, note: 'speaker', sources: ['speaker label'] },
  ],
  topics: [{ title: 'Alpine Retail Group overdue receivables', start: 285, end: 324, url: '/documents/doc_monthly_finance_review?start=285&end=324' }],
  decisions: [
    {
      id: 'dec_monthly_finance_review_1',
      title: 'Payment plan for Alpine Retail Group instead of a credit hold',
      description: 'Finance and Sales will agree a payment plan in three instalments.',
      date: '2026-10-20',
      department: 'Finance',
      status: 'decided',
      owner: { id: 'emp_camille_dubois', name: 'Camille Dubois', title: 'Key Account Manager', department: 'Sales' },
      has_owner: true,
      decided_by: [{ id: 'emp_sofia_ricci', name: 'Sofia Ricci', title: 'Chief Financial Officer', department: 'Finance' }],
      project: null,
      meeting: { id: 'mtg_monthly_finance_review', title: 'Monthly Finance Review - October 2026', date: '2026-10-20' },
      affects: ['Finance', 'Sales'],
      origin: 'seed',
      source: { document_id: 'doc_monthly_finance_review', document_title: 'Monthly Finance Review - October 2026', excerpt: 'Finance and Sales will agree a payment plan in three instalments with Alpine Retail Group.', start: 1046, end: 1248, url: '/documents/doc_monthly_finance_review?start=1046&end=1248' },
      updated_at: '2026-10-20T11:27:00Z',
      rationale: null,
      alternatives: null,
    },
  ],
  action_items: [
    {
      id: 'act_monthly_finance_review_1',
      text: 'Agree the payment plan with the finance director of Alpine Retail Group',
      owner: { id: 'emp_camille_dubois', name: 'Camille Dubois', title: 'Key Account Manager', department: 'Sales' },
      owner_name: 'Camille Dubois',
      deadline: '2026-11-23',
      status: 'open',
      overdue: true,
      project: null,
      meeting: { id: 'mtg_monthly_finance_review', title: 'Monthly Finance Review - October 2026', date: '2026-10-20' },
      origin: 'extracted',
      source: { document_id: 'doc_monthly_finance_review', document_title: 'Monthly Finance Review - October 2026', excerpt: 'Camille Dubois to agree the payment plan by 23 November 2026.', start: 1258, end: 1368, url: '/documents/doc_monthly_finance_review?start=1258&end=1368' },
      updated_at: '2026-10-20T11:27:00Z',
    },
  ],
  risks: [{ text: 'If the overdue receivables are not collected, the credit line will be needed.', start: 1376, end: 1493, url: '/documents/doc_monthly_finance_review?start=1376&end=1493' }],
  follow_ups: [],
  methods: { participants: 'rules: attendee line and speaker labels', topics: 'rules: agenda list', decisions: 'rules: explicit Decision lines', action_items: 'rules: explicit Action lines', risks: 'rules: explicit lines', follow_ups: 'rules: explicit lines' },
  summary_engine: 'extractive',
}

/* --------------------------------------------------------------- Insights */

export function insight(overrides: Partial<InsightOut> = {}): InsightOut {
  return {
    id: 'ins_1',
    type: 'conflicting_terms',
    type_label: 'Conflicting terms between documents',
    title: 'Conflicting payment terms for Helvetia Components AG: Net 30 vs Net 45',
    explanation: '2 current documents state different payment terms for Helvetia Components AG.',
    severity: 'high',
    status: 'open',
    evidence: [
      { value: 'Net 30', kind: 'document', document_id: 'doc_supplier_onboarding_sheet', document_title: 'Supplier Onboarding Sheet', excerpt: 'Supplier: Helvetia Components AG; Payment terms: Net 30', start: 167, end: 375, label: 'Net 30', date: '2026-10-27' },
      { value: 'Net 45', kind: 'document', document_id: 'doc_helvetia_master_supply_agreement', document_title: 'Master Supply Agreement - Helvetia Components AG', excerpt: 'Payment terms: Net 45 days from the date of a correct invoice.', start: 1086, end: 1148, label: 'Net 45', date: '2026-07-09' },
    ],
    record_refs: [{ type: 'supplier', id: 'sup_helvetia', name: 'Helvetia Components AG' }],
    question: 'What are the payment terms for Helvetia Components AG?',
    created_at: '2026-11-26T18:12:33Z',
    updated_at: '2026-11-26T18:12:33Z',
    ...overrides,
  }
}

export const insights: InsightList = {
  items: [insight(), insight({ id: 'ins_2', type: 'stale_project', type_label: 'Project without a recent update', title: 'Warehouse Automation Pilot has had no update for 47 days', severity: 'medium', evidence: [{ kind: 'record', record_type: 'project', record_id: 'prj_warehouse_pilot', label: 'Project record', excerpt: 'Warehouse Automation Pilot: last update recorded on 10 October 2026.' }], record_refs: [], question: 'What is the latest status of Warehouse Automation Pilot?' })],
  counts: { open: 2, investigating: 0, dismissed: 0 },
  types: [
    { type: 'conflicting_terms', label: 'Conflicting terms between documents', count: 1 },
    { type: 'stale_project', label: 'Project without a recent update', count: 1 },
  ],
}

/* ----------------------------------------------------------- Data sources */

export function source(overrides: Partial<DataSource> = {}): DataSource {
  return {
    key: 'sharepoint',
    name: 'SharePoint',
    category: 'documents',
    category_label: 'Documents',
    description: 'Sites and document libraries.',
    lettermark: 'SP',
    colour: '#0f766e',
    status: 'not_connected',
    status_label: 'Not connected',
    kind: 'stub',
    real_available: false,
    simulator_available: true,
    simulated: false,
    auth: 'oauth',
    requirements: ['A Microsoft Entra app registration (client id and secret)', 'Admin consent for the Graph API permissions'],
    production_path: 'Microsoft Graph delta queries, with site permissions mapped to document access.',
    sync_frequency: 'manual',
    sync_note: 'This prototype syncs on demand only. The frequency is stored for a scheduled sync in production.',
    last_sync_at: null,
    data_categories: ['Documents'],
    available_categories: ['Documents', 'Pages'],
    permission_mode: 'company',
    permission_modes: [
      { value: 'company', label: 'Company-wide' },
      { value: 'department', label: 'Department of each item' },
    ],
    settings: {},
    simulated_documents: 0,
    last_run: null,
    can_manage: true,
    ...overrides,
  }
}

export const sources: DataSourceList = {
  items: [
    source(),
    source({ key: 'slack', name: 'Slack', lettermark: 'SL', colour: '#7e22ce', category: 'communication', category_label: 'Communication', status: 'simulated', status_label: 'Simulated', simulated: true, simulated_documents: 2 }),
    source({ key: 'rest_api', name: 'REST APIs', lettermark: 'RA', colour: '#7c3aed', category: 'data', category_label: 'Data', status: 'connected', status_label: 'Connected', kind: 'real', real_available: true, simulator_available: false, auth: 'none', requirements: [] }),
    source({ key: 'csv', name: 'CSV', lettermark: 'CS', colour: '#475569', category: 'data', category_label: 'Data', status: 'built_in', status_label: 'Built in', kind: 'built_in', real_available: true, simulator_available: false, auth: 'none', requirements: [] }),
  ],
  counts: { not_connected: 1, simulated: 1, connected: 1, built_in: 1, error: 0 },
  sync_note: 'This prototype syncs on demand only. The frequency is stored for a scheduled sync in production.',
  categories: [
    { key: 'documents', label: 'Documents' },
    { key: 'communication', label: 'Communication' },
    { key: 'business_systems', label: 'Business systems' },
    { key: 'data', label: 'Data' },
  ],
  frequencies: ['manual', 'hourly', 'daily', 'weekly'],
}

/* ------------------------------------------------------------------ Admin */

export const modelSettings: ModelSettings = {
  connected: false,
  provider: null,
  model: null,
  label: 'Deterministic engine: no language model connected',
  providers: [
    { id: 'openai', name: 'OpenAI', needs_key: true, configured: true, key_hint: 'x9Qa', key_source: 'file', base_url: 'https://api.openai.com/v1', base_url_editable: true },
    { id: 'ollama', name: 'Ollama (local)', needs_key: false, configured: false, key_hint: null, key_source: null, base_url: 'http://127.0.0.1:11434/v1', base_url_editable: true },
  ],
  note: 'Keys are stored in the data folder, outside the application, and are never returned by the API.',
}

export const tokenCreated: ApiTokenCreated = {
  id: 'tok_1',
  name: 'Operations platform',
  prefix: 'cb_live_ab12',
  created_at: '2026-11-26T18:00:00Z',
  last_used_at: null,
  revoked_at: null,
  active: true,
  token: 'cb_live_ab12-shown-once-example',
  note: 'Copy the token now. It is stored as a hash and cannot be shown again.',
}

/* ------------------------------------------------------------- Home, people */

export const home: Home = {
  company: { id: 'novatech', name: 'NovaTech Solutions', is_demo: 1 },
  counters: { connected_data_sources: 1, simulated_data_sources: 2, indexed_documents: 40, knowledge_records: 83, active_projects: 9, recent_decisions: 6, recent_knowledge_updates: 5, open_insights: 10, graph_nodes: 144 },
  counter_notes: { connected_data_sources: 'Built-in sources and connectors whose real connection check succeeded. Simulated connectors are counted separately.' },
  recent_decisions: [{ id: 'dec_1', title: 'Express freight for the delayed shipments', date: '2026-11-20', department: 'Operations', owner: null }],
  activity: [
    { id: 2, kind: 'source.synced', title: 'Simulated sync of Slack', summary: 'Simulated sync: 2 sample items sent to the pipeline.', actor: { id: 'emp_marco_bellini', name: 'Marco Bellini' }, record_type: 'data_source', record_id: 'slack', department: '', simulated: true, created_at: '2026-11-26T11:33:00Z', link: null },
    { id: 1, kind: 'document.indexed', title: 'New plan indexed: Cloud Migration Architecture and Wave Plan', summary: 'Target platform: Nordlicht Cloud GmbH.', actor: { id: 'emp_alessandro_russo', name: 'Alessandro Russo' }, record_type: 'document', record_id: 'doc_cloud', department: 'Engineering', simulated: false, created_at: '2026-11-21T11:33:00Z', link: '/documents/doc_cloud' },
  ],
  what_changed: {
    engine: 'computed',
    engine_label: 'Computed from records: no language model connected',
    week: { days: 7, since: '2026-11-19', lines: [{ kind: 'documents_added', count: 2, text: '2 new documents indexed (1 spreadsheet, 1 plan).', items: [{ type: 'document', id: 'doc_cloud', title: 'Cloud Migration Architecture and Wave Plan' }], link: '/documents?sort=created' }] },
    month: { days: 30, since: '2026-10-27', lines: [{ kind: 'documents_added', count: 12, text: '12 new documents indexed.', items: [], link: '/documents?sort=created' }] },
  },
  insights: [insight()],
  reference_date: '2026-11-26',
  today: '2026-11-26',
}

export const people: PeopleList = {
  items: [
    { id: 'emp_stefan_novak', name: 'Stefan Novak', email: 'stefan.novak@novatech.example', title: 'Procurement Analyst', department: 'Procurement', role: 'employee', role_label: 'Employee', manager_id: 'emp_luca_ferraro', is_executive: false, expertise: ['SAP procurement implementation'], responsibilities: 'Maintains approval workflows.', location: 'Turin', active: true, can_sign_in: true, projects: [{ id: 'prj_sap_procurement', name: 'SAP Procurement Implementation', role: 'lead' }], documents_authored: 1 },
    { id: 'emp_luca_ferraro', name: 'Luca Ferraro', email: 'luca.ferraro@novatech.example', title: 'Head of Procurement', department: 'Procurement', role: 'department_head', role_label: 'Department Head', manager_id: null, is_executive: false, expertise: ['sourcing strategy'], responsibilities: 'Leads procurement.', location: 'Turin', active: true, can_sign_in: true, projects: [], documents_authored: 3 },
  ],
  total: 2,
  departments: [{ id: 'dep_procurement', name: 'Procurement', head_id: 'emp_luca_ferraro', head_name: 'Luca Ferraro', headcount: 10, description: 'Sourcing, supplier quality and contracts.', listed: 2 }],
}

export const expertise: ExpertiseResults = {
  query: 'SAP procurement implementation',
  results: [
    {
      person: people.items[0],
      score: 10.3,
      evidence: [
        {
          kind: 'project_lead',
          label: 'Project lead',
          text: 'Project lead of SAP Procurement Implementation',
          weight: 3,
          record: { type: 'project', id: 'prj_sap_procurement', title: 'SAP Procurement Implementation' },
          evidence: { document_id: 'doc_sap_procurement_lessons_learned', document_title: 'SAP Procurement Implementation Lessons Learned', quote: 'Stefan Novak led the project.', start: 306, end: 335 },
          date: '2026-01-30',
        },
      ],
      evidence_count: 1,
    },
  ],
  method: 'Documented evidence only: project roles, authored documents, meeting participation and memory records.',
}
