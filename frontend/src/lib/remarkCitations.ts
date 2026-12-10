import { splitCitations } from './citations'

// Minimal mdast shapes, to avoid depending on @types/mdast directly.
interface MdNode {
  type: string
  value?: string
  children?: MdNode[]
  data?: { hName?: string; hProperties?: Record<string, unknown> }
}

/**
 * remark plugin: replaces [n] marker groups inside text nodes with `<span data-cite="1,2">` elements,
 * which CitedMarkdown renders as citation chips. Code, inline code and links are left alone.
 */
export function remarkCitations(options: { known?: (n: number) => boolean } = {}) {
  return (tree: MdNode) => {
    walk(tree, options.known)
  }
}

function walk(node: MdNode, known?: (n: number) => boolean) {
  if (!node.children || node.type === 'link' || node.type === 'linkReference') return
  const next: MdNode[] = []
  for (const child of node.children) {
    if (child.type === 'text' && typeof child.value === 'string') {
      const segments = splitCitations(child.value, known)
      if (segments.length === 1 && segments[0].type === 'text') {
        next.push(child)
        continue
      }
      for (const seg of segments) {
        if (seg.type === 'text') next.push({ type: 'text', value: seg.value })
        else next.push({ type: 'citeGroup', children: [], data: { hName: 'span', hProperties: { dataCite: seg.nums.join(',') } } })
      }
    } else {
      walk(child, known)
      next.push(child)
    }
  }
  node.children = next
}
