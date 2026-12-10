// Turn a line drawn with the Pencil into one hanzi-writer stroke: a median (the centre line Hanzi
// Writer checks the child's strokes against, and animates along) and an outline (the filled shape).
// Coordinates are Make Me a Hanzi's: a 1024 box, y up, drawn on screen as y_screen = 900 - y.

export const flipY = (y) => 900 - y

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1])

// Evenly spaced points along a polyline.
export function resample(pts, spacing) {
  if (pts.length < 2) return pts.slice()
  const out = [pts[0]]
  let carry = 0
  for (let i = 1; i < pts.length; i++) {
    let [ax, ay] = pts[i - 1]
    const [bx, by] = pts[i]
    let seg = Math.hypot(bx - ax, by - ay)
    while (carry + seg >= spacing) {
      const t = (spacing - carry) / seg
      ax += (bx - ax) * t
      ay += (by - ay) * t
      out.push([ax, ay])
      seg = Math.hypot(bx - ax, by - ay)
      carry = 0
    }
    carry += seg
  }
  const last = pts[pts.length - 1]
  if (dist(out[out.length - 1], last) > spacing * 0.3) out.push(last)
  return out
}

// Moving average (ends fixed) to take the wobble out of a hand-drawn line.
export function smooth(pts, passes = 2) {
  let p = pts
  for (let n = 0; n < passes; n++) {
    p = p.map((q, i) => (i === 0 || i === p.length - 1 ? q
      : [(p[i - 1][0] + 2 * q[0] + p[i + 1][0]) / 4, (p[i - 1][1] + 2 * q[1] + p[i + 1][1]) / 4]))
  }
  return p
}

// Ramer–Douglas–Peucker: the few points that keep the shape (Make Me a Hanzi medians have 2–10).
export function simplify(pts, eps) {
  if (pts.length < 3) return pts.slice()
  const [a, b] = [pts[0], pts[pts.length - 1]]
  const len = dist(a, b) || 1
  let worst = 0
  let at = 0
  for (let i = 1; i < pts.length - 1; i++) {
    const d = Math.abs((b[0] - a[0]) * (a[1] - pts[i][1]) - (a[0] - pts[i][0]) * (b[1] - a[1])) / len
    if (d > worst) { worst = d; at = i }
  }
  if (worst <= eps) return [a, b]
  return [...simplify(pts.slice(0, at + 1), eps).slice(0, -1), ...simplify(pts.slice(at), eps)]
}

const area = (poly) => poly.reduce((s, p, i) => {
  const q = poly[(i + 1) % poly.length]
  return s + p[0] * q[1] - q[0] * p[1]
}, 0) / 2

// All pieces wound the same way, so the nonzero fill draws their union (no holes where they overlap).
const ccw = (poly) => (area(poly) < 0 ? poly.slice().reverse() : poly)

const ring = (poly) => `M ${poly.map(([x, y]) => `${Math.round(x)} ${Math.round(y)}`).join(' L ')} Z`

// The outline: a round blob at each point and a band between neighbours, the width easing from r0
// at the start to r1 at the end (a brush lifts at the end of a stroke).
export function outlinePath(pts, r0, r1 = r0) {
  const n = pts.length
  const r = (i) => (n === 1 ? r0 : r0 + (r1 - r0) * (i / (n - 1)))
  const parts = []
  pts.forEach((p, i) => {
    const k = 12
    parts.push(ccw(Array.from({ length: k }, (_, j) => {
      const a = (j / k) * Math.PI * 2
      return [p[0] + Math.cos(a) * r(i), p[1] + Math.sin(a) * r(i)]
    })))
  })
  for (let i = 1; i < n; i++) {
    const [p, q] = [pts[i - 1], pts[i]]
    const len = dist(p, q)
    if (len < 0.5) continue
    const nx = -(q[1] - p[1]) / len
    const ny = (q[0] - p[0]) / len
    const [a, b] = [r(i - 1), r(i)]
    parts.push(ccw([[p[0] + nx * a, p[1] + ny * a], [q[0] + nx * b, q[1] + ny * b],
      [q[0] - nx * b, q[1] - ny * b], [p[0] - nx * a, p[1] - ny * a]]))
  }
  return parts.map(ring).join(' ')
}

// Raw Pencil points (data coordinates) → { stroke, median }, or null if it was only a tap.
export function strokeFromDrawing(raw, radius) {
  if (raw.length < 2) return null
  let path = smooth(resample(raw, 12), 3)
  if (dist(path[0], path[path.length - 1]) < 6 && path.length < 4) return null
  const median = simplify(path, 8).map(([x, y]) => [Math.round(x), Math.round(y)])
  path = resample(path, Math.max(8, radius / 2.5))
  return { stroke: outlinePath(path, radius, radius * 0.8), median }
}

// Rough width of a standard stroke, so a redrawn one matches its neighbours.
export function guessRadius(data) {
  const w = []
  data.strokes.forEach((s, i) => {
    const m = data.medians[i]
    const len = m.slice(1).reduce((a, p, j) => a + dist(p, m[j]), 0)
    const nums = s.match(/-?\d+(\.\d+)?/g)?.map(Number) || []
    const xs = nums.filter((_, j) => j % 2 === 0)
    const ys = nums.filter((_, j) => j % 2 === 1)
    if (len < 150 || !xs.length) return
    // Area of the outline's bounding box is a poor proxy; use the polygon area of its points.
    const poly = xs.map((x, j) => [x, ys[j]])
    w.push(Math.abs(area(poly)) / len / 2)
  })
  if (!w.length) return 34
  w.sort((a, b) => a - b)
  return Math.round(Math.min(60, Math.max(18, w[Math.floor(w.length / 2)])))
}
