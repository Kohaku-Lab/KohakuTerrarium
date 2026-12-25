/** The words of a ``kt.ui`` node as Markdown, for a component whose drawing fails. */

import { COMPONENTS, own } from "@/features/chat/widgets/ktui/markup/words.js"
import { resolveText } from "./runtime.js"

// Said to the creature or read by a program, not by the reader.
const SILENT = new Set(["html.source", "button.message", "form.message", "chart.x", "text.alt"])

/** ``node`` and what is inside it, one paragraph for each text, one line for each entry. */
export function spokenWords(node, scope) {
  const out = []
  const read = (one) => {
    for (const [key, { kind }] of Object.entries(own(COMPONENTS, one?.type) || {})) {
      const value = one[key]
      if (value === undefined || SILENT.has(`${one.type}.${key}`)) continue
      if (["text", "literal", "url"].includes(kind)) out.push(resolveText(value, scope))
      else if (kind === "list") out.push(listed(value, scope))
      else if (kind === "child") read(value)
      else if (kind === "children" || kind === "tabs") value.forEach(read)
    }
  }
  read(node)
  return out.filter(Boolean).join("\n\n")
}

function listed(value, scope) {
  if (!Array.isArray(value)) return ""
  return value.map((entry) => `- ${flat(entry, scope).join(" · ")}`).join("\n")
}

function flat(value, scope) {
  if (value !== null && typeof value === "object")
    return Object.values(value).flatMap((one) => flat(one, scope))
  return [resolveText(value, scope)]
}
