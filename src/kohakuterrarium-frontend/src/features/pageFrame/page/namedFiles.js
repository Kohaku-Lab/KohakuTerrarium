/** What the text of a page says of files by their place on the disk (see `onDisk`). */

const PLACE = String.raw`(?:file:|[a-z]:[\\/]|\.\.[\\/]|/(?!/))`
const QUOTED = new RegExp(`(["'\`])(${PLACE}(?:(?!\\1)[^<>\\n])*)\\1`, "gi")
const BARE = new RegExp(`(?:=|url\\()\\s*(${PLACE}[^\\s"'\`<>)]*)`, "gi")
const LOADED = new RegExp(
  `(\\s(?:src|poster|href)\\s*=\\s*)(["'])(${PLACE}(?:(?!\\2)[^<>\\n])*)\\2`,
  "gi",
)
const LOADED_BARE = new RegExp(`(\\s(?:src|poster|href)=)(${PLACE}[^\\s"'\`<>]*)(?=[\\s>])`, "gi")
const IN_STYLE = new RegExp(
  `(url\\(\\s*)(["']?)(${PLACE}(?:(?!\\2)[^<>)\\n])*)\\2(?=\\s*\\))`,
  "gi",
)
const A_FILE = /\.\w{1,12}(?:[?#].*)?$/s

const read = (text) => text.replaceAll("&amp;", "&")

/** The whole paths of the files outside the folder of `disk` that stand in `html`. */
export function filesElsewhere(html, { wholeOf, addressOf }) {
  const found = new Set()
  const look = (text) => {
    const name = read(text)
    if (!A_FILE.test(name) || name.includes("${")) return
    const whole = wholeOf(name)
    if (whole && addressOf(name) === null) found.add(whole)
  }
  for (const match of html.matchAll(QUOTED)) look(match[2])
  for (const match of html.matchAll(BARE)) look(match[1])
  return [...found]
}

/** `html` with the addresses from which `disk` loads those files in the place of their names. */
export function withAddresses(html, { addressOf }) {
  const at = (text) => {
    const address = text.includes("${") ? null : addressOf(read(text))
    return address === null ? text : address.replaceAll("&", "&amp;")
  }
  return html
    .replace(LOADED, (_, before, quote, text) => `${before}${quote}${at(text)}${quote}`)
    .replace(LOADED_BARE, (_, before, text) => before + at(text))
    .replace(IN_STYLE, (_, before, quote, text) => `${before}${quote}${at(text)}${quote}`)
}

/** The whole path of the folder of a page, from that of its file and its name `own` below the folder. */
export function rootOf(whole, own) {
  const path = String(whole || "").replaceAll("\\", "/")
  const isWhole = /^(?:[a-z]:)?\//i.test(path) && path.endsWith(`/${own}`)
  return isWhole ? path.slice(0, -own.length) : ""
}
