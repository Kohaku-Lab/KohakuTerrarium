import { extractTextPreview } from "@/features/chat/message/multimodal"
import { plainLine } from "@/features/chat/message/plainText"

/**
 * What a session is about, as it was written; "" without a summary. The prompts of a Gem
 * are the notes that wake it, not words of the user, and do not count.
 */
export function writtenSummary(session) {
  if (session?.kept_by?.kind === "gem" && session.summary_source === "heuristic") return ""
  return (session?.summary || "").trim()
}

/** What the user said first in a session, "" in one of a Gem. */
export function firstSaid(session) {
  if (session?.kept_by?.kind === "gem") return ""
  return plainLine(extractTextPreview(session?.preview, 200))
}

/** Which of them a session is called by in every list, and that name: ["", ""] without one. */
export function calledBy(session) {
  const names = [
    ["title", (session?.title || "").trim()],
    ["summary", plainLine(writtenSummary(session))],
    ["first", firstSaid(session)],
  ]
  return names.find(([, name]) => name) || ["", ""]
}

/** The name of a session in every list: its title, its one-line summary or what was said first. */
export function sessionLabel(session) {
  return calledBy(session)[1]
}

/** What a project says of a team that has creatures at work in it and stands under another. */
export function teamHere(t, row) {
  return t("lab.rail.projects.teamHere", { name: sessionLabel(row) || row.config_name })
}

/** User-facing labels never replace the storage key used for session operations. */
export function savedSessionLabel(session) {
  const candidates = [
    session?.terrarium_name,
    session?.creatures?.length === 1 ? session.creatures[0] : session?.agents?.[0],
    session?.session_name,
    session?.name,
  ]
  return candidates.find((value) => typeof value === "string" && value.trim())?.trim() || ""
}
