// Named aliases over the types generated from the backend's OpenAPI schema (`npm run gen:api`).
// The interfaces further down narrow the few payload parts the schema leaves as free-form objects.
import type { components } from './schema'

type S = components['schemas']

export type Me = S['Me']
export type DemoUser = S['DemoUser']
export type CompanyOut = S['CompanyOut']
export type EngineStatus = S['EngineStatus']
export type SystemStatus = S['SystemStatus']
export type MetaOptions = S['MetaOptions']
export type MetaOption = S['MetaOption']
export type Home = S['Home']
export type ActivityOut = S['ActivityOut']
export type ChangeLine = S['ChangeLine']
export type NotificationList = S['NotificationList']
export type NotificationOut = S['NotificationOut']
export type SearchResults = S['SearchResults']
export type ExplorerResults = S['ExplorerResults']
export type ExplorerItem = S['ExplorerItem']
export type Answer = S['Answer']
export type Citation = S['Citation']
export type Conversation = S['Conversation']
export type ConversationSummary = S['ConversationSummary']
export type Suggestions = S['Suggestions']
export type GraphOut = S['GraphOut']
export type GraphNode = S['GraphNode']
export type GraphEdge = S['GraphEdge']
export type GraphNodeDetail = S['GraphNodeDetail']
export type GraphNeighbour = S['GraphNeighbour']
export type GraphSearchHit = S['GraphSearchHit']
export type DocumentList = S['DocumentList']
export type DocumentOut = S['DocumentOut']
export type DocumentDetail = S['DocumentDetail']
export type DocumentText = S['DocumentText']
export type DocumentSearch = S['DocumentSearch']
export type DocumentAccess = S['DocumentAccess']
export type UploadResponse = S['UploadResponse']
export type UploadResult = S['UploadResult']
export type JobView = S['JobView']
export type StageView = S['StageView']
export type MemoryList = S['MemoryList']
export type MemoryOut = S['MemoryOut']
export type MemoryCreate = S['MemoryCreate']
export type MemoryHistoryEntry = S['MemoryHistoryEntry']
export type PeopleList = S['PeopleList']
export type PersonOut = S['PersonOut']
export type PersonProfile = S['PersonProfile']
export type PersonRef = S['PersonRef']
export type ExpertiseResults = S['ExpertiseResults']
export type ProjectList = S['ProjectList']
export type ProjectOut = S['ProjectOut']
export type ProjectDetail = S['ProjectDetail']
export type SupplierOut = S['SupplierOut']
export type CustomerOut = S['CustomerOut']
export type ContractOut = S['ContractOut']
export type ProcessOut = S['ProcessOut']
export type MeetingList = S['MeetingList']
export type MeetingOut = S['MeetingOut']
export type MeetingReport = S['MeetingReport']
export type DecisionList = S['DecisionList']
export type DecisionOut = S['DecisionOut']
export type ActionItemList = S['ActionItemList']
export type ActionItemOut = S['ActionItemOut']
export type SourceExcerpt = S['SourceExcerpt']
export type InsightList = S['InsightList']
export type InsightOut = S['InsightOut']
export type DataSourceList = S['DataSourceList']
export type DataSource = S['DataSource']
export type SyncRun = S['SyncRun']
export type SyncResult = S['SyncResult']
export type ConnectResult = S['ConnectResult']
export type CsvPreview = S['CsvPreview']
export type ImportResult = S['ImportResult']
export type RestPullResult = S['RestPullResult']
export type AdminUserList = S['AdminUserList']
export type AdminUser = S['AdminUser']
export type AccessPolicies = S['AccessPolicies']
export type ApiToken = S['ApiToken']
export type ApiTokenCreated = S['ApiTokenCreated']
export type AuditList = S['AuditList']
export type AuditEntry = S['AuditEntry']
export type ModelSettings = S['ModelSettings']
export type ModelTest = S['ModelTest']
export type ReindexResult = S['ReindexResult']
export type ResetResult = S['ResetResult']

/** `trace` of an answer: the schema types its four parts as free-form objects. */
export interface TraceUnderstanding {
  question_type?: string
  question_type_label?: string
  entities?: { type: string; name: string; id?: string; via?: string }[]
  departments?: string[]
  time?: { label?: string; start?: string; end?: string } | null
  document_types?: string[]
  keywords?: string[]
  wants_latest?: boolean
  used_previous_turn?: boolean
  notes?: string[]
}
export interface TraceRetrieval {
  engine?: string
  searchable_documents?: number
  searchable_passages?: number
  candidates?: number
  passages_kept?: number
  documents_kept?: number
  evidence_coverage?: number
  matched_terms?: string[]
  missing_terms?: string[]
  /** Terms that no passage this user may open contains in any form. */
  unknown_terms?: string[]
  phrase_matches?: string[]
  boosts?: string[]
  top_passages?: { document_id: string; title: string; section?: string | null; score: number; reasons?: string[]; superseded?: boolean; cited?: boolean }[]
}
export interface TracePermission {
  applied?: boolean
  user?: string
  role?: string
  role_label?: string
  department?: string
  searchable_documents?: number
  note?: string
}
export interface TraceAnswer {
  strategy?: string
  engine?: string
  sentences?: number
  cited_sentences?: number
  dropped_sentences?: number
  citations?: number
  abstained?: boolean
  abstain_reason?: string | null
  model_note?: string
  notes?: string[]
}

/** One piece of evidence under an insight (a document passage or a record). */
export interface InsightEvidence {
  kind?: string
  label?: string
  value?: string
  document_id?: string | null
  document_title?: string | null
  doc_type?: string | null
  date?: string | null
  excerpt?: string | null
  start?: number | null
  end?: number | null
  record_type?: string | null
  record_id?: string | null
  title?: string | null
  url?: string | null
  [key: string]: unknown
}
export interface InsightRecordRef {
  type: string
  id: string
  name?: string
  title?: string
}
