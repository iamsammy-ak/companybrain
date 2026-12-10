/** The description of an extracted decision is often its source sentence: no need to print it twice. */
export function sameText(a: string | null | undefined, b: string | null | undefined): boolean {
  const norm = (s: string | null | undefined) => (s ?? '').replace(/s+/g, ' ').trim()
  return norm(a) !== '' && norm(a) === norm(b)
}
