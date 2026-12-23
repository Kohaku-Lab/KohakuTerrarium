/** What a person types, pastes or scans to name a server, and how a server's address is shown. */

import { inEditor } from "@/platform/desktop/vscode/editor"
import { normaliseHostUrl } from "@/platform/hosts/hosts"

export { pageOrigin } from "@/platform/hosts/pageOrigin"

const LOOPBACK = /^(localhost|127(\.\d+){3}|\[::1\]|::1)$/
const NUMERIC = /^(\d+(\.\d+){3}|\[[0-9a-f:]+\])$/i

export const isLoopback = (hostname) => LOOPBACK.test(hostname)

/** An address without its scheme. */
export const shownAddress = (url) => String(url || "").replace(/^https?:\/\//, "")

function parseLink(text) {
  const link = new URL(text)
  const scheme = (link.searchParams.get("scheme") || "http").toLowerCase()
  if (!["http", "https"].includes(scheme) || !link.host) return null
  const [token, code] = ["token", "code"].map((name) => link.searchParams.get(name) || "")
  return { urls: [`${scheme}://${link.host}`], token, ...(code && { code }) }
}

/** The address as given, then its origin when it was copied from inside the app. */
function withOrigin(url) {
  const base = normaliseHostUrl(`${url.origin}${url.pathname}`)
  return base === url.origin ? [base] : [base, url.origin]
}

/**
 * The addresses to try for `text`, best first, and the token or code it carries: a
 * `ktconnect://` link, or an address with or without its scheme. Null when it
 * is neither.
 */
export function parseHostInput(text) {
  const input = String(text || "").trim()
  if (!input || /\s/.test(input)) return null
  try {
    if (/^ktconnect:/i.test(input)) return parseLink(input)
    if (/^https?:\/\//i.test(input)) return { urls: withOrigin(new URL(input)), token: "" }
    if (/^[a-z][a-z\d+.-]*:\/\//i.test(input)) return null
    const { hostname, port } = new URL(`http://${input}`)
    if (!hostname) return null
    const local = port || isLoopback(hostname) || NUMERIC.test(hostname) || !hostname.includes(".")
    let schemes = local ? ["http", "https"] : ["https", "http"]
    if (window.location.protocol === "https:" && !inEditor() && !isLoopback(hostname))
      schemes = ["https"]
    const urls = schemes.flatMap((scheme) => withOrigin(new URL(`${scheme}://${input}`)))
    return { urls: [...new Set(urls)], token: "" }
  } catch {
    return null
  }
}

/** Whether the browser refuses `url` because this page came over https and that server does not speak it. */
export function isMixedContent(url) {
  if (inEditor() || window.location.protocol !== "https:" || !/^http:\/\//i.test(url)) return false
  try {
    return !isLoopback(new URL(url).hostname)
  } catch {
    return false
  }
}
