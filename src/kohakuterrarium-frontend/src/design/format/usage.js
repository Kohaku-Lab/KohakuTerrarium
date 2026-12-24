/** Tokens, running time and the share of a context as text and tone. */

/** A token count as "950", "12.3K", "400K", "1M", "2.5M". */
export function formatTokens(n) {
  const v = Number(n) || 0
  const scaled = (unit, suffix) => `${(v / unit).toFixed(1).replace(/\.0$/, "")}${suffix}`
  if (v >= 999_950) return scaled(1_000_000, "M")
  if (v >= 1000) return scaled(1000, "K")
  return String(v)
}

/** "42s", "17m", "3h 05m", "2d 4h" since `createdAt` (ISO or ms); "—" when unknown. */
export function formatUptime(createdAt, now = Date.now()) {
  const start = typeof createdAt === "number" ? createdAt : createdAt ? Date.parse(createdAt) : NaN
  if (!Number.isFinite(start)) return "—"
  const sec = Math.max(0, Math.floor((now - start) / 1000))
  if (sec < 60) return `${sec}s`
  const m = Math.floor(sec / 60)
  if (m < 60) return `${m}m`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}h ${String(m % 60).padStart(2, "0")}m`
  return `${Math.floor(h / 24)}d ${h % 24}h`
}

/** Whole percent of `used` against `limit`, clamped to [0, 100]; 0 when either is unknown. */
export function percentOf(used, limit) {
  if (!limit || !used) return 0
  return Math.max(0, Math.min(100, Math.round((used / limit) * 100)))
}

/** Tone of a context percentage: calm below 60, warn below 80, bad above. */
export function contextTone(pct) {
  if (pct >= 80) return "bad"
  if (pct >= 60) return "warn"
  return "ok"
}
