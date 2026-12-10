import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, type Simulation, type SimulationLinkDatum, type SimulationNodeDatum } from 'd3-force'
import type { GraphEdge, GraphNode } from '../../api/types'
import { nodeRadius, traceShape, typeStyle, type Shape } from './graphStyle'

export interface GraphCanvasHandle {
  zoomBy: (factor: number) => void
  fit: () => void
  centerOn: (id: string) => void
}

interface SimNode extends SimulationNodeDatum {
  id: string
  type: string
  typeLabel: string
  label: string
  subtitle: string
  degree: number
  r: number
  color: string
  shape: Shape
}

interface SimLink extends SimulationLinkDatum<SimNode> {
  source: SimNode
  target: SimNode
  key: string
  label: string
  evidence: boolean
}

interface Transform {
  k: number
  x: number
  y: number
}

interface Props {
  nodes: GraphNode[]
  edges: GraphEdge[]
  selectedId: string | null
  /** Node ids to ring (search matches reported by the API). */
  matches: string[]
  onSelect: (id: string | null) => void
  /** Double click: focus the graph on this node's neighbourhood. */
  onFocusNode: (id: string) => void
  label: string
}

interface Tooltip {
  x: number
  y: number
  node: SimNode
  connections: number
}

const MIN_K = 0.15
const MAX_K = 4

function token(name: string, fallback: string): string {
  const raw = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return raw ? raw.split(/\s+/).join(', ') : fallback
}

function truncateLabel(text: string, max = 30): string {
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text
}

/** Labels appear for the best-connected nodes first and for more nodes as you zoom in. */
function degreeCut(k: number): number {
  if (k < 0.45) return 18
  if (k < 0.7) return 13
  if (k < 1) return 10
  if (k < 1.4) return 7
  if (k < 2) return 3
  return 0
}

export const GraphCanvas = forwardRef<GraphCanvasHandle, Props>(function GraphCanvas({ nodes, edges, selectedId, matches, onSelect, onFocusNode, label }, ref) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const simRef = useRef<Simulation<SimNode, SimLink> | null>(null)
  const nodesRef = useRef<SimNode[]>([])
  const linksRef = useRef<SimLink[]>([])
  const byId = useRef(new Map<string, SimNode>())
  const adjacency = useRef(new Map<string, Set<string>>())
  const positions = useRef(new Map<string, { x: number; y: number }>())
  const transform = useRef<Transform>({ k: 1, x: 0, y: 0 })
  const size = useRef({ w: 0, h: 0 })
  const hoverId = useRef<string | null>(null)
  const selectedRef = useRef<string | null>(selectedId)
  const matchRef = useRef(new Set<string>())
  const frame = useRef(0)
  const cameraAnim = useRef(0)
  const needsFit = useRef(true)
  const colors = useRef({ edge: '135, 144, 173', bg: '9, 12, 24', panel: '15, 19, 35', line: '53, 62, 96', fg: '233, 236, 246', fg2: '174, 181, 204', violet: '160, 147, 250', blue: '96, 165, 255' })
  const [tooltip, setTooltip] = useState<Tooltip | null>(null)

  /* ------------------------------------------------------------- drawing */

  const draw = useCallback(() => {
    frame.current = 0
    const canvas = canvasRef.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return
    const { w, h } = size.current
    if (w === 0 || h === 0) return
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    const t = transform.current
    const c = colors.current
    const active = hoverId.current ?? selectedRef.current
    const near = active ? adjacency.current.get(active) : undefined
    const selected = selectedRef.current

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, w, h)
    ctx.save()
    ctx.translate(t.x, t.y)
    ctx.scale(t.k, t.k)

    const px = 1 / t.k
    const links = linksRef.current
    const hot: SimLink[] = []

    // Quiet edges first, in two batches (evidence-backed solid, directory-only dashed).
    for (const dashed of [false, true]) {
      ctx.beginPath()
      for (const link of links) {
        if (link.evidence === dashed) continue
        if (active && (link.source.id === active || link.target.id === active)) {
          hot.push(link)
          continue
        }
        ctx.moveTo(link.source.x ?? 0, link.source.y ?? 0)
        ctx.lineTo(link.target.x ?? 0, link.target.y ?? 0)
      }
      ctx.setLineDash(dashed ? [4 * px, 4 * px] : [])
      ctx.lineWidth = px
      ctx.strokeStyle = `rgba(${c.edge}, ${active ? 0.07 : 0.3})`
      ctx.stroke()
    }
    ctx.setLineDash([])

    // Edges of the hovered or selected node, with arrowheads.
    const seenHot = new Set<string>()
    for (const link of hot) {
      if (seenHot.has(link.key)) continue
      seenHot.add(link.key)
      const sx = link.source.x ?? 0
      const sy = link.source.y ?? 0
      const tx = link.target.x ?? 0
      const ty = link.target.y ?? 0
      const dx = tx - sx
      const dy = ty - sy
      const len = Math.hypot(dx, dy) || 1
      const ux = dx / len
      const uy = dy / len
      const ex = tx - ux * (link.target.r * 1.25 + 3 * px)
      const ey = ty - uy * (link.target.r * 1.25 + 3 * px)
      ctx.beginPath()
      ctx.moveTo(sx, sy)
      ctx.lineTo(ex, ey)
      ctx.setLineDash(link.evidence ? [] : [4 * px, 4 * px])
      ctx.lineWidth = 1.6 * px
      ctx.strokeStyle = `rgba(${c.violet}, 0.9)`
      ctx.stroke()
      ctx.setLineDash([])
      const a = 6.5 * px
      ctx.beginPath()
      ctx.moveTo(ex, ey)
      ctx.lineTo(ex - ux * a - uy * a * 0.55, ey - uy * a + ux * a * 0.55)
      ctx.lineTo(ex - ux * a + uy * a * 0.55, ey - uy * a - ux * a * 0.55)
      ctx.closePath()
      ctx.fillStyle = `rgba(${c.violet}, 0.95)`
      ctx.fill()
    }

    // Nodes.
    for (const node of nodesRef.current) {
      const x = node.x ?? 0
      const y = node.y ?? 0
      const dim = Boolean(active) && node.id !== active && !near?.has(node.id)
      ctx.globalAlpha = dim ? 0.16 : 1
      if (node.id === selected) {
        ctx.beginPath()
        ctx.arc(x, y, node.r * 1.3 + 7 * px, 0, Math.PI * 2)
        ctx.fillStyle = `rgba(${c.violet}, 0.18)`
        ctx.fill()
        ctx.lineWidth = 1.5 * px
        ctx.strokeStyle = `rgba(${c.fg}, 0.95)`
        ctx.stroke()
      } else if (matchRef.current.has(node.id)) {
        ctx.beginPath()
        ctx.arc(x, y, node.r * 1.3 + 5 * px, 0, Math.PI * 2)
        ctx.setLineDash([3 * px, 3 * px])
        ctx.lineWidth = 1.5 * px
        ctx.strokeStyle = `rgba(${c.blue}, 0.95)`
        ctx.stroke()
        ctx.setLineDash([])
      }
      traceShape(ctx, node.shape, x, y, node.r)
      ctx.fillStyle = node.color
      ctx.fill()
      ctx.lineJoin = 'round'
      ctx.lineWidth = 2 * px
      ctx.strokeStyle = `rgb(${c.bg})`
      ctx.stroke()
    }
    ctx.globalAlpha = 1
    ctx.restore()

    // Labels are drawn in screen space so the type size stays constant at every zoom level.
    const placed: [number, number, number, number][] = []
    const collides = (x0: number, y0: number, x1: number, y1: number) => placed.some((p) => x0 < p[2] && x1 > p[0] && y0 < p[3] && y1 > p[1])
    const cut = degreeCut(t.k)
    const order = [...nodesRef.current].sort((a, b) => {
      const pa = a.id === active ? 2 : near?.has(a.id) ? 1 : 0
      const pb = b.id === active ? 2 : near?.has(b.id) ? 1 : 0
      return pb - pa || b.degree - a.degree
    })
    ctx.textBaseline = 'top'
    ctx.textAlign = 'center'
    ctx.lineJoin = 'round'
    for (const node of order) {
      const isActive = node.id === active
      const isNear = Boolean(near?.has(node.id))
      const priority = isActive || isNear || node.id === selected || matchRef.current.has(node.id)
      if (active && !priority) continue
      if (!priority && node.degree < cut) continue
      const sx = (node.x ?? 0) * t.k + t.x
      const sy = (node.y ?? 0) * t.k + t.y
      if (sx < -80 || sx > w + 80 || sy < -30 || sy > h + 30) continue
      ctx.font = `${isActive ? 600 : 500} ${isActive ? 12.5 : 11.5}px "Inter Variable", Inter, system-ui, sans-serif`
      const text = truncateLabel(node.label, isActive ? 46 : 28)
      const tw = ctx.measureText(text).width
      const top = sy + node.r * 1.3 * t.k + 4
      const box: [number, number, number, number] = [sx - tw / 2 - 3, top - 1, sx + tw / 2 + 3, top + 15]
      if (!isActive && collides(...box)) continue
      placed.push(box)
      ctx.lineWidth = 3.5
      ctx.strokeStyle = `rgba(${c.bg}, 0.92)`
      ctx.strokeText(text, sx, top)
      ctx.fillStyle = isActive ? `rgb(${c.fg})` : `rgba(${c.fg2}, ${isNear ? 1 : 0.92})`
      ctx.fillText(text, sx, top)
    }

    // Relation labels on the edges of the hovered or selected node.
    if (active && hot.length > 0) {
      ctx.font = '500 10.5px "Inter Variable", Inter, system-ui, sans-serif'
      ctx.textBaseline = 'middle'
      const done = new Set<string>()
      for (const link of hot) {
        if (done.has(link.key)) continue
        done.add(link.key)
        const mx = (((link.source.x ?? 0) + (link.target.x ?? 0)) / 2) * t.k + t.x
        const my = (((link.source.y ?? 0) + (link.target.y ?? 0)) / 2) * t.k + t.y
        if (mx < 0 || mx > w || my < 0 || my > h) continue
        const text = truncateLabel(link.label, 34)
        const tw = ctx.measureText(text).width
        const box: [number, number, number, number] = [mx - tw / 2 - 6, my - 9, mx + tw / 2 + 6, my + 9]
        if (collides(...box)) continue
        placed.push(box)
        ctx.beginPath()
        ctx.roundRect(box[0], box[1], box[2] - box[0], box[3] - box[1], 6)
        ctx.fillStyle = `rgba(${c.panel}, 0.94)`
        ctx.fill()
        ctx.lineWidth = 1
        ctx.strokeStyle = `rgba(${c.violet}, 0.5)`
        ctx.stroke()
        ctx.fillStyle = `rgb(${c.fg2})`
        ctx.fillText(text, mx, my + 0.5)
      }
    }
  }, [])

  const requestDraw = useCallback(() => {
    if (frame.current === 0) frame.current = requestAnimationFrame(draw)
  }, [draw])

  /* -------------------------------------------------------------- camera */

  const setTransform = useCallback(
    (next: Transform, animate: boolean) => {
      cancelAnimationFrame(cameraAnim.current)
      const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
      if (!animate || reduced) {
        transform.current = next
        requestDraw()
        return
      }
      const from = { ...transform.current }
      const started = performance.now()
      const step = (now: number) => {
        const p = Math.min(1, (now - started) / 420)
        const e = 1 - Math.pow(1 - p, 3)
        transform.current = { k: from.k + (next.k - from.k) * e, x: from.x + (next.x - from.x) * e, y: from.y + (next.y - from.y) * e }
        requestDraw()
        if (p < 1) cameraAnim.current = requestAnimationFrame(step)
      }
      cameraAnim.current = requestAnimationFrame(step)
    },
    [requestDraw],
  )

  const fit = useCallback(
    (animate: boolean) => {
      const list = nodesRef.current
      const { w, h } = size.current
      if (list.length === 0 || w === 0 || h === 0) return
      let x0 = Infinity
      let y0 = Infinity
      let x1 = -Infinity
      let y1 = -Infinity
      for (const n of list) {
        x0 = Math.min(x0, (n.x ?? 0) - n.r)
        y0 = Math.min(y0, (n.y ?? 0) - n.r)
        x1 = Math.max(x1, (n.x ?? 0) + n.r)
        y1 = Math.max(y1, (n.y ?? 0) + n.r)
      }
      const pad = Math.min(72, w * 0.08)
      const k = Math.max(MIN_K, Math.min(1.8, Math.min((w - pad * 2) / Math.max(1, x1 - x0), (h - pad * 2) / Math.max(1, y1 - y0))))
      setTransform({ k, x: w / 2 - ((x0 + x1) / 2) * k, y: h / 2 - ((y0 + y1) / 2) * k }, animate)
    },
    [setTransform],
  )

  const zoomAt = useCallback(
    (factor: number, cx: number, cy: number, animate: boolean) => {
      const t = transform.current
      const k = Math.max(MIN_K, Math.min(MAX_K, t.k * factor))
      const ratio = k / t.k
      setTransform({ k, x: cx - (cx - t.x) * ratio, y: cy - (cy - t.y) * ratio }, animate)
    },
    [setTransform],
  )

  useImperativeHandle(
    ref,
    () => ({
      zoomBy: (factor) => zoomAt(factor, size.current.w / 2, size.current.h / 2, true),
      fit: () => fit(true),
      centerOn: (id) => {
        const node = byId.current.get(id)
        if (!node) return
        const k = Math.max(transform.current.k, 1.15)
        setTransform({ k, x: size.current.w / 2 - (node.x ?? 0) * k, y: size.current.h / 2 - (node.y ?? 0) * k }, true)
      },
    }),
    [fit, zoomAt, setTransform],
  )

  /* ---------------------------------------------------------- simulation */

  useEffect(() => {
    const cs = colors.current
    colors.current = {
      edge: token('--fg-3', cs.edge),
      bg: token('--bg', cs.bg),
      panel: token('--panel', cs.panel),
      line: token('--line-strong', cs.line),
      fg: token('--fg', cs.fg),
      fg2: token('--fg-2', cs.fg2),
      violet: token('--violet', cs.violet),
      blue: token('--blue', cs.blue),
    }
  }, [])

  useEffect(() => {
    const known = positions.current
    const simNodes: SimNode[] = nodes.map((n) => {
      const style = typeStyle(n.type)
      const p = known.get(n.id)
      return { id: n.id, type: n.type, typeLabel: n.type_label, label: n.label, subtitle: n.subtitle, degree: n.degree, r: nodeRadius(n.degree), color: style.color, shape: style.shape, x: p?.x, y: p?.y }
    })
    const map = new Map(simNodes.map((n) => [n.id, n]))
    const adj = new Map<string, Set<string>>()
    const merged = new Map<string, SimLink & { labels: string[] }>()
    for (const e of edges) {
      const source = map.get(e.source)
      const target = map.get(e.target)
      if (!source || !target || source === target) continue
      if (!adj.has(source.id)) adj.set(source.id, new Set())
      if (!adj.has(target.id)) adj.set(target.id, new Set())
      adj.get(source.id)?.add(target.id)
      adj.get(target.id)?.add(source.id)
      // Several relations between the same two records share one line; the label lists them.
      const key = source.id < target.id ? `${source.id}|${target.id}` : `${target.id}|${source.id}`
      const existing = merged.get(key)
      if (existing) {
        if (!existing.labels.includes(e.label)) existing.labels.push(e.label)
        existing.evidence = existing.evidence || e.has_evidence
      } else {
        merged.set(key, { source, target, key, label: e.label, labels: [e.label], evidence: e.has_evidence })
      }
    }
    const simLinks: SimLink[] = [...merged.values()].map((l) => ({ ...l, label: l.labels.length > 2 ? `${l.labels.slice(0, 2).join(', ')} +${l.labels.length - 2}` : l.labels.join(', ') }))

    nodesRef.current = simNodes
    linksRef.current = simLinks
    byId.current = map
    adjacency.current = adj

    const fresh = simNodes.filter((n) => !known.has(n.id)).length
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    // Pull harder along the short side of the canvas, so the layout uses a wide or a tall view.
    const box = wrapRef.current?.getBoundingClientRect()
    const wide = !box || box.width >= box.height
    const sim = forceSimulation<SimNode, SimLink>(simNodes)
      .force(
        'link',
        forceLink<SimNode, SimLink>(simLinks)
          .id((d) => d.id)
          .distance((l) => 36 + (l.source.r + l.target.r) * 1.2)
          .strength((l) => 0.6 / Math.min(Math.max(1, adj.get(l.source.id)?.size ?? 1), Math.max(1, adj.get(l.target.id)?.size ?? 1))),
      )
      .force('charge', forceManyBody<SimNode>().strength((d) => -120 - d.r * 8).distanceMax(600))
      .force('x', forceX<SimNode>(0).strength(wide ? 0.07 : 0.19))
      .force('y', forceY<SimNode>(0).strength(wide ? 0.19 : 0.07))
      .force('collide', forceCollide<SimNode>((d) => d.r * 1.3 + 7).iterations(2))
      .velocityDecay(0.4)
      .stop()

    // Settle a new layout before the first paint, so the graph appears composed instead of exploding into place.
    const mostlyNew = fresh > simNodes.length * 0.4
    if (mostlyNew) {
      sim.alpha(1)
      sim.tick(reduced ? 320 : 260)
      needsFit.current = true
    }
    sim.on('tick', requestDraw)
    if (!reduced) sim.alpha(mostlyNew ? 0.06 : fresh > 0 ? 0.5 : 0.08).restart()
    else if (!mostlyNew && fresh > 0) sim.alpha(0.6).tick(160)
    simRef.current = sim

    if (needsFit.current && size.current.w > 0) {
      needsFit.current = false
      fit(false)
    }
    requestDraw()

    return () => {
      sim.stop()
      for (const n of simNodes) if (Number.isFinite(n.x) && Number.isFinite(n.y)) known.set(n.id, { x: n.x as number, y: n.y as number })
    }
  }, [nodes, edges, requestDraw, fit])

  useEffect(() => {
    selectedRef.current = selectedId
    requestDraw()
  }, [selectedId, requestDraw])

  useEffect(() => {
    matchRef.current = new Set(matches)
    requestDraw()
  }, [matches, requestDraw])

  /* ---------------------------------------------------------------- size */

  useEffect(() => {
    const wrap = wrapRef.current
    const canvas = canvasRef.current
    if (!wrap || !canvas) return
    const resize = () => {
      const rect = wrap.getBoundingClientRect()
      const w = Math.max(1, Math.floor(rect.width))
      const h = Math.max(1, Math.floor(rect.height))
      const first = size.current.w === 0
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      // Keep the same world point in the middle of the view when the panel opens or the window resizes.
      if (!first) {
        transform.current = { ...transform.current, x: transform.current.x + (w - size.current.w) / 2, y: transform.current.y + (h - size.current.h) / 2 }
      }
      size.current = { w, h }
      canvas.width = Math.floor(w * dpr)
      canvas.height = Math.floor(h * dpr)
      canvas.style.width = `${w}px`
      canvas.style.height = `${h}px`
      if (first || needsFit.current) {
        needsFit.current = false
        fit(false)
      }
      draw()
    }
    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(wrap)
    return () => observer.disconnect()
  }, [draw, fit])

  /* -------------------------------------------------------- interactions */

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return

    const toWorld = (cx: number, cy: number) => {
      const t = transform.current
      return { x: (cx - t.x) / t.k, y: (cy - t.y) / t.k }
    }
    const local = (e: { clientX: number; clientY: number }) => {
      const rect = canvas.getBoundingClientRect()
      return { x: e.clientX - rect.left, y: e.clientY - rect.top }
    }
    const hit = (cx: number, cy: number, slack = 5): SimNode | null => {
      const p = toWorld(cx, cy)
      const k = transform.current.k
      let best: SimNode | null = null
      let bestDist = Infinity
      for (const n of nodesRef.current) {
        const d = Math.hypot((n.x ?? 0) - p.x, (n.y ?? 0) - p.y)
        const reach = Math.max(n.r * 1.25 + slack / k, 9 / k)
        if (d <= reach && d < bestDist) {
          best = n
          bestDist = d
        }
      }
      return best
    }
    const setHover = (node: SimNode | null) => {
      const id = node?.id ?? null
      if (hoverId.current === id) return
      hoverId.current = id
      canvas.style.cursor = node ? 'pointer' : 'grab'
      if (node) {
        const t = transform.current
        setTooltip({ node, x: (node.x ?? 0) * t.k + t.x, y: (node.y ?? 0) * t.k + t.y - node.r * 1.3 * t.k - 10, connections: adjacency.current.get(node.id)?.size ?? 0 })
      } else {
        setTooltip(null)
      }
      requestDraw()
    }

    const pointers = new Map<number, { x: number; y: number }>()
    let mode: 'idle' | 'pan' | 'node' | 'pinch' = 'idle'
    let dragNode: SimNode | null = null
    let startX = 0
    let startY = 0
    let moved = false
    let pinchDist = 0
    let lastTap = 0
    let lastTapId: string | null = null

    const onDown = (e: PointerEvent) => {
      if (e.pointerType === 'mouse' && e.button !== 0) return
      canvas.setPointerCapture(e.pointerId)
      const p = local(e)
      pointers.set(e.pointerId, p)
      cancelAnimationFrame(cameraAnim.current)
      if (pointers.size === 2) {
        const [a, b] = [...pointers.values()]
        pinchDist = Math.hypot(a.x - b.x, a.y - b.y)
        mode = 'pinch'
        if (dragNode) {
          dragNode.fx = null
          dragNode.fy = null
          dragNode = null
        }
        return
      }
      startX = p.x
      startY = p.y
      moved = false
      const node = hit(p.x, p.y, e.pointerType === 'mouse' ? 4 : 12)
      if (node) {
        mode = 'node'
        dragNode = node
      } else {
        mode = 'pan'
        canvas.style.cursor = 'grabbing'
      }
    }

    const onMove = (e: PointerEvent) => {
      const p = local(e)
      const previous = pointers.get(e.pointerId)
      if (previous) pointers.set(e.pointerId, p)
      if (mode === 'pinch' && pointers.size >= 2) {
        const [a, b] = [...pointers.values()]
        const dist = Math.hypot(a.x - b.x, a.y - b.y)
        if (pinchDist > 0) zoomAt(dist / pinchDist, (a.x + b.x) / 2, (a.y + b.y) / 2, false)
        pinchDist = dist
        return
      }
      if (mode === 'idle') {
        if (e.pointerType === 'mouse') setHover(hit(p.x, p.y))
        return
      }
      if (!moved && Math.hypot(p.x - startX, p.y - startY) > 4) moved = true
      if (!moved || !previous) return
      if (mode === 'pan') {
        const t = transform.current
        transform.current = { ...t, x: t.x + (p.x - previous.x), y: t.y + (p.y - previous.y) }
        requestDraw()
      } else if (mode === 'node' && dragNode) {
        const world = toWorld(p.x, p.y)
        dragNode.fx = world.x
        dragNode.fy = world.y
        dragNode.x = world.x
        dragNode.y = world.y
        setTooltip(null)
        const sim = simRef.current
        if (sim && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) sim.alphaTarget(0.18).restart()
        requestDraw()
      }
    }

    const onUp = (e: PointerEvent) => {
      const p = local(e)
      pointers.delete(e.pointerId)
      if (canvas.hasPointerCapture(e.pointerId)) canvas.releasePointerCapture(e.pointerId)
      if (mode === 'pinch') {
        if (pointers.size < 2) mode = 'idle'
        return
      }
      const node = dragNode
      if (node) {
        node.fx = null
        node.fy = null
        simRef.current?.alphaTarget(0)
      }
      if (!moved) {
        const target = node ?? hit(p.x, p.y, e.pointerType === 'mouse' ? 4 : 12)
        const now = performance.now()
        if (target && lastTapId === target.id && now - lastTap < 350) {
          onFocusNode(target.id)
          lastTapId = null
        } else {
          onSelect(target?.id ?? null)
          lastTap = now
          lastTapId = target?.id ?? null
        }
      }
      dragNode = null
      mode = 'idle'
      canvas.style.cursor = hoverId.current ? 'pointer' : 'grab'
    }

    const onLeave = () => {
      if (mode === 'idle') setHover(null)
    }

    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const p = local(e)
      const delta = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY
      zoomAt(Math.exp(-delta * (e.ctrlKey ? 0.01 : 0.0016)), p.x, p.y, false)
      setTooltip(null)
    }

    const onKey = (e: KeyboardEvent) => {
      const t = transform.current
      const step = 60
      const { w, h } = size.current
      switch (e.key) {
        case '+':
        case '=':
          zoomAt(1.25, w / 2, h / 2, true)
          break
        case '-':
        case '_':
          zoomAt(0.8, w / 2, h / 2, true)
          break
        case '0':
          fit(true)
          break
        case 'ArrowLeft':
          setTransform({ ...t, x: t.x + step }, false)
          break
        case 'ArrowRight':
          setTransform({ ...t, x: t.x - step }, false)
          break
        case 'ArrowUp':
          setTransform({ ...t, y: t.y + step }, false)
          break
        case 'ArrowDown':
          setTransform({ ...t, y: t.y - step }, false)
          break
        case 'Escape':
          onSelect(null)
          break
        default:
          return
      }
      e.preventDefault()
    }

    canvas.addEventListener('pointerdown', onDown)
    canvas.addEventListener('pointermove', onMove)
    canvas.addEventListener('pointerup', onUp)
    canvas.addEventListener('pointercancel', onUp)
    canvas.addEventListener('pointerleave', onLeave)
    canvas.addEventListener('wheel', onWheel, { passive: false })
    canvas.addEventListener('keydown', onKey)
    return () => {
      canvas.removeEventListener('pointerdown', onDown)
      canvas.removeEventListener('pointermove', onMove)
      canvas.removeEventListener('pointerup', onUp)
      canvas.removeEventListener('pointercancel', onUp)
      canvas.removeEventListener('pointerleave', onLeave)
      canvas.removeEventListener('wheel', onWheel)
      canvas.removeEventListener('keydown', onKey)
    }
  }, [fit, onFocusNode, onSelect, requestDraw, setTransform, zoomAt])

  useEffect(
    () => () => {
      cancelAnimationFrame(frame.current)
      cancelAnimationFrame(cameraAnim.current)
    },
    [],
  )

  return (
    <div ref={wrapRef} className="relative h-full w-full overflow-hidden">
      <canvas
        ref={canvasRef}
        tabIndex={0}
        role="application"
        aria-label={label}
        aria-describedby="graph-keys"
        data-testid="graph-canvas"
        className="block h-full w-full cursor-grab touch-none select-none outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue"
      />
      <p id="graph-keys" className="sr-only">
        Drag to pan, scroll to zoom, click a node to select it, double click to focus on its neighbourhood. Keyboard: plus and minus zoom, arrow keys pan, zero fits the graph, Escape clears the selection. The search field above lists every node by name.
      </p>
      {tooltip && (
        <div
          role="tooltip"
          className="pointer-events-none absolute z-10 max-w-[260px] -translate-x-1/2 -translate-y-full rounded-lg border border-line-strong bg-panel/95 px-2.5 py-1.5 shadow-pop"
          style={{ left: Math.max(130, Math.min(size.current.w - 130, tooltip.x)), top: Math.max(48, tooltip.y) }}
        >
          <p className="text-[13px] font-medium leading-snug text-fg">{tooltip.node.label}</p>
          <p className="text-xs text-fg-3">
            {tooltip.node.typeLabel}
            {tooltip.node.subtitle ? ` · ${tooltip.node.subtitle}` : ''} · {tooltip.connections} {tooltip.connections === 1 ? 'connection' : 'connections'} shown
          </p>
        </div>
      )}
    </div>
  )
})
