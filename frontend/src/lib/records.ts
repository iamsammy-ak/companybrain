// Where a record lives in the web app. The backend usually sends a `url`; this covers references that only carry a type and an id.

export function recordUrl(type: string | null | undefined, id: string | null | undefined): string | null {
  if (!type || !id) return null
  switch (type) {
    case 'document':
      return `/documents/${id}`
    case 'employee':
    case 'person':
    case 'people':
      return `/people/${id}`
    case 'project':
      return `/projects/${id}`
    case 'decision':
      return `/decisions/${id}`
    case 'meeting':
      return `/meetings/${id}`
    case 'memory':
      return `/memory/${id}`
    case 'insight':
      return `/insights/${id}`
    case 'action_item':
    case 'action':
      return '/decisions?tab=actions'
    case 'supplier':
    case 'customer':
    case 'contract':
    case 'process':
    case 'department':
      return `/graph?focus=${type}:${id}`
    default:
      return null
  }
}

/** Open a document at a highlighted passage (character offsets into its extracted text). */
export function passageUrl(documentId: string, start?: number | null, end?: number | null): string {
  if (typeof start === 'number' && typeof end === 'number' && end > start) return `/documents/${documentId}?start=${start}&end=${end}`
  return `/documents/${documentId}`
}

/** The graph node id of a record: `<type>:<record id>`. */
export function graphNodeId(type: string, id: string): string {
  return `${type}:${id}`
}

export function graphUrl(type: string, id: string): string {
  return `/graph?focus=${encodeURIComponent(graphNodeId(type, id))}`
}
