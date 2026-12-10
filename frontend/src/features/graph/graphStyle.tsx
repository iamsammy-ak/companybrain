// How each entity type looks in the knowledge graph: one colour and one shape per type.
//
// Ten categories cannot all be told apart by colour alone (no ten-hue set passes an all-pairs
// colour-vision check on a dark surface), so identity never rests on colour: every type also has its
// own shape, the legend names both, and labels and the detail panel spell the type out.
// The colours sit in one lightness band and all clear 3:1 against the canvas.

export type Shape = 'circle' | 'square' | 'diamond' | 'triangle' | 'triangle-down' | 'page' | 'hexagon' | 'pentagon' | 'star' | 'octagon'

export interface TypeStyle {
  color: string
  shape: Shape
}

export const TYPE_STYLE: Record<string, TypeStyle> = {
  employee: { color: '#338ced', shape: 'circle' },
  department: { color: '#9887ef', shape: 'square' },
  project: { color: '#00a888', shape: 'diamond' },
  supplier: { color: '#e76624', shape: 'triangle' },
  customer: { color: '#e24d8b', shape: 'triangle-down' },
  document: { color: '#7286c4', shape: 'page' },
  meeting: { color: '#d28e05', shape: 'hexagon' },
  contract: { color: '#b0855a', shape: 'pentagon' },
  decision: { color: '#eb6263', shape: 'star' },
  process: { color: '#0aac23', shape: 'octagon' },
}

const FALLBACK: TypeStyle = { color: '#8790ad', shape: 'circle' }

export function typeStyle(type: string): TypeStyle {
  return TYPE_STYLE[type] ?? FALLBACK
}

/** Node radius from its number of connections: area grows with degree, within a readable range. */
export function nodeRadius(degree: number): number {
  return Math.max(5, Math.min(19, 4.5 + Math.sqrt(Math.max(0, degree)) * 2.6))
}

function polygon(sides: number, r: number, rotation: number): [number, number][] {
  const points: [number, number][] = []
  for (let i = 0; i < sides; i++) {
    const a = rotation + (i * 2 * Math.PI) / sides
    points.push([Math.cos(a) * r, Math.sin(a) * r])
  }
  return points
}

/** Outline of a shape centred on the origin, as polygon points (`null` for a circle). */
export function shapePoints(shape: Shape, r: number): [number, number][] | null {
  switch (shape) {
    case 'circle':
      return null
    case 'square': {
      const s = r * 0.88
      return [
        [-s, -s],
        [s, -s],
        [s, s],
        [-s, s],
      ]
    }
    case 'diamond':
      return polygon(4, r * 1.18, -Math.PI / 2)
    case 'triangle':
      return polygon(3, r * 1.25, -Math.PI / 2)
    case 'triangle-down':
      return polygon(3, r * 1.25, Math.PI / 2)
    case 'page': {
      const w = r * 0.78
      const h = r * 1.05
      const fold = r * 0.5
      return [
        [-w, -h],
        [w - fold, -h],
        [w, -h + fold],
        [w, h],
        [-w, h],
      ]
    }
    case 'hexagon':
      return polygon(6, r * 1.08, 0)
    case 'pentagon':
      return polygon(5, r * 1.12, -Math.PI / 2)
    case 'octagon':
      return polygon(8, r * 1.05, Math.PI / 8)
    case 'star': {
      const points: [number, number][] = []
      for (let i = 0; i < 10; i++) {
        const a = -Math.PI / 2 + (i * Math.PI) / 5
        const radius = i % 2 === 0 ? r * 1.3 : r * 0.62
        points.push([Math.cos(a) * radius, Math.sin(a) * radius])
      }
      return points
    }
  }
}

/** Trace a shape on a canvas at (x, y). The caller fills and strokes. */
export function traceShape(ctx: CanvasRenderingContext2D, shape: Shape, x: number, y: number, r: number): void {
  const points = shapePoints(shape, r)
  ctx.beginPath()
  if (!points) {
    ctx.arc(x, y, r, 0, Math.PI * 2)
    return
  }
  ctx.moveTo(x + points[0][0], y + points[0][1])
  for (let i = 1; i < points.length; i++) ctx.lineTo(x + points[i][0], y + points[i][1])
  ctx.closePath()
}

/** The same shape as an inline SVG, for the legend, filter chips and the detail panel. */
export function ShapeSwatch({ type, size = 14, className }: { type: string; size?: number; className?: string }) {
  const style = typeStyle(type)
  const r = 5.4
  const points = shapePoints(style.shape, r)
  return (
    <svg width={size} height={size} viewBox="-8 -8 16 16" className={className} aria-hidden data-shape={style.shape}>
      {points ? <polygon points={points.map((p) => p.join(',')).join(' ')} fill={style.color} strokeLinejoin="round" /> : <circle r={r} fill={style.color} />}
    </svg>
  )
}
