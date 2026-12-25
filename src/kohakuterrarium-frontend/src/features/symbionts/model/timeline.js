/** The timeline of a Symbiont: pages put together, and what each entry is on the screen. */

import { changeKey } from "@/features/symbionts/model/changeWords"

/**
 * `known` (oldest first) with the newest page (newest first) added. When the page does
 * not reach back to what is known, only the page is left and `kept` is false.
 */
export function joinPages(known, page) {
  const fresh = [...page].reverse()
  const last = known.at(-1)?.seq ?? 0
  const kept = known.length > 0 && (!fresh.length || fresh[0].seq <= last + 1)
  if (!kept) return { entries: fresh, kept, changed: fresh.length > 0 || known.length > 0 }
  const added = fresh.filter((entry) => entry.seq > last)
  return { entries: added.length ? [...known, ...added] : known, kept, changed: added.length > 0 }
}

const ICONS = {
  asks: "i-carbon-help",
  ended: "i-carbon-checkmark",
  failed: "i-carbon-warning-alt",
  interrupted: "i-carbon-stop",
  stopped: "i-carbon-stop",
  message: "i-carbon-chat",
  answer: "i-carbon-reply",
  joined: "i-carbon-login",
  left: "i-carbon-logout",
}
const DEEDS = {
  started: "i-carbon-add",
  continued: "i-carbon-play",
  asked: "i-carbon-send",
  wrote: "i-carbon-send",
  answered: "i-carbon-send",
  allowed: "i-carbon-checkmark-outline",
  denied: "i-carbon-close-outline",
  noted: "i-carbon-list",
  finished: "i-carbon-list-checked",
  set: "i-carbon-settings-adjust",
  point: "i-carbon-cursor-1",
}
const CHANGES = {
  interrupt: "i-carbon-stop",
  stop: "i-carbon-stop",
  end: "i-carbon-stop",
  model: "i-carbon-machine-learning-model",
  switch: "i-carbon-settings-adjust",
  times: "i-carbon-time",
  move: "i-carbon-arrow-right",
  hide: "i-carbon-view-off",
}

/**
 * `{side, icon, label, who, text, session, title, page}`. `side` is `user` and `told` for words
 * between the user and it, an answer of the user among them, `line` for everything it did or heard. `label` is a key of
 * `symbionts.*`, given the entry and `who`; `text` are words as they were written; `page` is the place of
 * a setting it changed.
 */
export function shown(entry) {
  const choices = (entry.choices || []).join(" | ")
  const text = [entry.text, choices].filter(Boolean).join("\n")
  if (entry.kind === "answered") return { side: "user", text: entry.text }
  if (entry.kind === "user" || entry.kind === "told") return { side: entry.kind, text }
  // Words it wrote are addressed `SESSION/CREATURE` in one piece.
  const [session, ...inside] = (entry.session || "").split("/")
  const who = entry.creature || inside.join("/")
  const base = { side: "line", who, text, session, title: entry.title || "" }
  if (entry.kind !== "did") {
    return { ...base, icon: ICONS[entry.kind] || "i-carbon-dot-mark", label: `news.${entry.kind}` }
  }
  if (!(entry.do in DEEDS)) {
    const icon = CHANGES[entry.do] || "i-carbon-edit"
    const label = changeKey(entry)
    // Without words of its own it is told as the server wrote it down.
    return label ? { ...base, icon, label, text: "" } : { ...base, icon, label: "did.changed" }
  }
  // The title of a started session stands on its link.
  const words = entry.do === "started" || entry.do === "continued" ? "" : text
  const page = entry.do === "set" ? entry.page : ""
  return { ...base, icon: DEEDS[entry.do], label: `did.${entry.do}`, text: words, page }
}

/** `9:05` of a server time, which is seconds since 1970. */
export function clockTime(seconds) {
  const date = new Date(seconds * 1000)
  return `${date.getHours()}:${String(date.getMinutes()).padStart(2, "0")}`
}
