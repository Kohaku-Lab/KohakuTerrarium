/** Number scales of a chart: round steps, readable numbers and their unit. */

const COMPACT_FROM = 10_000
// Below this share of the largest value, the smallest is close enough to zero to show zero.
const NEAR_ZERO = 0.6

// Units a name may carry in brackets, as in "latency (ms)"; anything with a slash is one too.
const UNITS = new Set(
  (
    "% ‰ ns us µs ms s sec min h hr d day days B KB MB GB TB KiB MiB GiB tokens " +
    "$ € £ ¥ NT$ US$ USD EUR GBP JPY TWD CNY KRW ₩ °C °F K W kW kWh V A Hz kHz MHz GHz " +
    "mm cm m km g kg t ml mL L px 秒 分 分鐘 分钟 小時 小时 時間 天 日 年 元 円 원 萬 万 人 次 件 個 个"
  ).split(" "),
)
const BEFORE = /[$€£¥₩]$/
const TIGHT = new Set(["%", "‰", "°C", "°F"])

export const finite = (v) => typeof v === "number" && Number.isFinite(v)

/** `{name, unit}` of a label such as "latency (ms)"; an unknown bracket stays in the name. */
export function splitUnit(label) {
  const match = /^(.*\S)\s*[([（]\s*([^()[\]（）]{1,10}?)\s*[)\]）]$/.exec(label)
  if (!match || !(UNITS.has(match[2]) || /^[^\s/]+\/[^\s/]+$/.test(match[2])))
    return { name: label, unit: "" }
  return { name: match[1], unit: match[2] }
}

/** The distance between two grid lines: 1, 2 or 5 times a power of ten. */
export function niceStep(span, count) {
  const raw = span / count
  const power = 10 ** Math.floor(Math.log10(raw))
  const share = raw / power
  const step = share <= 1 ? 1 : share <= 2 ? 2 : share <= 5 ? 5 : 10
  return step * power
}

/**
 * The value axis of `values`: `{low, high, step, ticks}` on round numbers.
 * Zero is always on it unless `fromData` is set and the values lie far from zero.
 */
export function valueScale(values, { fromData = false, count = 4 } = {}) {
  let low = Infinity
  let high = -Infinity
  for (const v of values) {
    if (v < low) low = v
    if (v > high) high = v
  }
  if (low > high) [low, high] = [0, 1]
  const far =
    fromData && low !== high && (low > 0 ? low / high : high < 0 && high / low) > NEAR_ZERO
  if (!far) [low, high] = [Math.min(0, low), Math.max(0, high)]
  if (low === high) high = low + 1
  const whole = [...values].every(Number.isInteger)
  const step = Math.max(niceStep(high - low, count), whole ? 1 : 0)
  const first = Math.floor(low / step + 1e-9)
  const last = Math.ceil(high / step - 1e-9)
  const ticks = Array.from({ length: last - first + 1 }, (_, i) =>
    Number(((first + i) * step).toPrecision(12)),
  )
  return { low: ticks[0], high: ticks[ticks.length - 1], step, ticks }
}

function withUnit(number, unit) {
  if (!unit) return number
  if (BEFORE.test(unit))
    return number.startsWith("-") ? `-${unit}${number.slice(1)}` : unit + number
  return TIGHT.has(unit) ? number + unit : `${number} ${unit}`
}

/** Whether `unit` stands at every number of an axis instead of once above it. */
export const unitOnTicks = (unit) => TIGHT.has(unit) || BEFORE.test(unit)

/** The writer of axis numbers for `scale`: one style, in thousands or millions once it reaches them. */
export function axisFormat({ low, high, step }, unit, locale) {
  const compact = Math.max(Math.abs(low), Math.abs(high)) >= COMPACT_FROM
  const digits = Math.min(10, Math.max(0, -Math.floor(Math.log10(step) + 1e-9)))
  const format = new Intl.NumberFormat(locale, {
    maximumFractionDigits: compact ? 2 : digits,
    minimumFractionDigits: compact ? 0 : digits,
    ...(compact && { notation: "compact" }),
  })
  return (v) => withUnit(format.format(v === 0 ? 0 : v), unitOnTicks(unit) ? unit : "")
}

/** A single value in full, as a tooltip or table writes it. */
export function valueFormat(unit, locale) {
  const long = new Intl.NumberFormat(locale, { maximumFractionDigits: 2 })
  const short = new Intl.NumberFormat(locale, { maximumSignificantDigits: 4 })
  return (v) => {
    if (!finite(v)) return "–"
    return withUnit((Math.abs(v) >= 100 || Number.isInteger(v) ? long : short).format(v), unit)
  }
}

function charWidth(char) {
  if (char.codePointAt(0) > 0x2e7f) return 1
  if (/[.,:;'|!ijlt ]/.test(char)) return 0.34
  return /[0-9A-Z%$€£¥mw]/.test(char) ? 0.68 : 0.58
}

/** About how wide `text` is at `size` pixels; CJK characters are square. */
export function textWidth(text, size = 12) {
  let ems = 0
  for (const char of text) ems += charWidth(char)
  return ems * size
}

/** `text` cut with an ellipsis to fit `width` pixels. */
export function fitText(text, width, size = 12) {
  if (textWidth(text, size) <= width) return text
  let out = ""
  for (const char of text) {
    if (textWidth(`${out}${char}…`, size) > width) break
    out += char
  }
  return `${out.trimEnd()}…`
}
