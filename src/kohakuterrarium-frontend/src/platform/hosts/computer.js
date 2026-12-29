/** The KT of a computer as the app of a phone finds it: what was scanned or typed, and whether it answers. */

import { parseHostInput } from "@/platform/hosts/address"

const TIMEOUT_MS = 8000
const PAIR = /[#&]pair=([\w-]+)/
const LINK = /#connect=(.+)$/
/** What the address for paired devices says to a stranger. */
const STRANGER = "pairing_required"

/**
 * What `text` names: `{ link }` for a `ktconnect://` link, also inside the address of a page;
 * `{ urls, code }` for the addresses to try, best first, with the code that `text` carries or
 * the typed `code`. Null when it is neither.
 */
export function readComputer(text, code = "") {
  const input = String(text || "").trim()
  const inside = LINK.exec(input)
  if (inside) return { link: decodeURIComponent(inside[1]) }
  if (/^ktconnect:/i.test(input)) return parseHostInput(input) && { link: input }
  const found = parseHostInput(input)
  if (!found) return null
  const urls = [...new Set(found.urls.map((url) => new URL(url).origin))]
  return { urls, code: PAIR.exec(input)?.[1] || String(code).trim() }
}

const ask = (url, mode) =>
  fetch(`${url}/healthz`, {
    mode,
    cache: "no-store",
    credentials: "omit",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  })

/** What is at `url`: `kt`, `pairs` for one that lets in paired devices only, `other` for something that does not say so, or "" for nothing. */
export async function whatAnswers(url) {
  try {
    const answer = await ask(url, "cors")
    const body = await answer.json().catch(() => null)
    if (body?.detail?.error === STRANGER) return "pairs"
    return body?.status === "ok" ? "kt" : "other"
  } catch {
    // A page may not read every answer, but it learns that there is one.
    return ask(url, "no-cors").then(
      () => "other",
      () => "",
    )
  }
}

/** The first of `urls` where a KT answers, else where anything does, as `{ url, what }`; null for none. */
export async function findComputer(urls) {
  let other = null
  for (const url of urls) {
    const what = await whatAnswers(url)
    if (["kt", "pairs"].includes(what)) return { url, what }
    if (what) other ??= { url, what }
  }
  return other
}

/** The page of the computer at `url`, which pairs this device when it gets a `code`. */
export const pageOf = (url, code) => (code ? `${url}/#pair=${encodeURIComponent(code)}` : `${url}/`)
