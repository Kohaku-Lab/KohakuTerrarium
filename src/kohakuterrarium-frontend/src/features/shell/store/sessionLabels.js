import { plainLine } from "@/features/chat/message/plainText"

/**
 * What a session is about, as it was written; "" without a summary. The prompts of a Gem
 * are the notes that wake it, not words of the user, and do not count.
 */
export function writtenSummary(session) {
  if (session?.kept_by?.kind === "gem" && session.summary_source === "heuristic") return ""
  return (session?.summary || "").trim()
}

/** The name of a session in every list: its title, else its one-line summary, else "". */
export function sessionLabel(session) {
  return (session?.title || "").trim() || plainLine(writtenSummary(session))
}

/** User-facing labels never replace the storage key used for session operations. */
export function savedSessionLabel(session) {
  const candidates = [
    session?.terrarium_name,
    session?.agents?.[0],
    session?.session_name,
    session?.name,
  ]
  return candidates.find((value) => typeof value === "string" && value.trim())?.trim() || ""
}
