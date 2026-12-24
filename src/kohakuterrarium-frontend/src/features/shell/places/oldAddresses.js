/** The addresses older versions of KT wrote, as the places of today (`places.js`). */

import { isRetired } from "@/platform/navigation/addresses"

const PAGES = {
  settings: ["settings"],
  registry: ["library"],
  studio: ["studio"],
  sessions: ["history"],
  new: ["lab"],
}

function decoded(part) {
  try {
    return decodeURIComponent(part)
  } catch {
    return ""
  }
}

/** `/?tabs=a,b&active=1`: the tab shown last comes first. */
function tabsOf(params) {
  const ids = (params.get("tabs") || "").split(",").filter(Boolean)
  if (!ids.length) return null
  const shown = ids[Math.min(parseInt(params.get("active"), 10) || 0, ids.length - 1)]
  return ["tabs", shown || ids[0], ...ids]
}

/** The place an address of an older version meant, or null for one of today. */
export function oldPlace({ pathname, searchParams }) {
  if (pathname === "/") return tabsOf(searchParams)
  if (!isRetired(pathname)) return null
  const parts = pathname.split("/").filter(Boolean).map(decoded)
  if (parts[0] === "mobile") parts.shift()
  const [page, name] = parts
  if (!page) return ["lab"]
  if (page === "sessions" && name) return ["history", name]
  if (Object.hasOwn(PAGES, page)) return PAGES[page]
  if (page === "detached") return ["session", (name || "").split("--")[0]]
  // `/mobile/ID` was a session as `/instances/ID` and `/editor/ID` were.
  if (["instances", "editor"].includes(page)) return name ? ["session", name] : ["lab"]
  return page === "panel-debug" ? ["lab"] : ["session", page]
}
