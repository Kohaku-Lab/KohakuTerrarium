/**
 * What a tool call writes while the model still writes it, as `tool_args_progress`
 * frames bring it: `{name, index, part, text, chars, pearl, kind, title}`, with
 * `finished` and `call` (its label, `canvas[a1b2c3]`) once the call runs, and
 * `pearlId` and `versionId` once it was kept.
 */

function withPart(draft, frame) {
  const part = frame.draft
  if (!part || typeof part.text !== "string") return draft
  const begins = part.part === 0 || part.whole === true
  const follows = draft && draft.index === frame.index && part.part === draft.part + 1
  // Without the part before, what comes makes no text.
  if (!begins && !follows) return null
  return {
    name: frame.name,
    index: frame.index,
    chars: frame.chars,
    turn_index: frame.turn_index,
    branch_id: frame.branch_id,
    pearl: part.pearl || "",
    kind: part.kind || "",
    title: part.title || "",
    part: part.part,
    text: begins ? part.text : draft.text + part.text,
    finished: false,
  }
}

/** The name of a tool without the short id a running call carries. */
export const toolOf = (label) => String(label || "").replace(/\[[^\]]*\]$/, "")

/** Whether the version in `frame` is the one `draft` was for; several calls may run at once. */
function became(draft, frame) {
  if (draft.pearl) return draft.pearl === frame.pearl_id
  return !draft.title || draft.title === frame.title
}

/** The draft after `frame`, or null when nothing is being written any more. */
export function nextToolDraft(draft, frame) {
  if (frame.type === "tool_args_progress") return withPart(draft, frame)
  if (!draft) return null
  const kept = Boolean(draft.versionId)
  switch (frame.type) {
    case "processing_start":
      return null
    case "processing_end":
    case "processing_error":
    case "idle":
      return kept ? draft : null
    case "model_recovery":
      return frame.phase && !draft.finished ? null : draft
    case "pearl_version":
      if (!draft.finished || kept || frame.made_by === "user" || !became(draft, frame)) return draft
      return { ...draft, pearlId: frame.pearl_id, versionId: frame.version_id }
    case "activity":
      if (frame.activity_type === "tool_start") {
        if (toolOf(frame.name) !== draft.name || kept) return draft
        return { ...draft, finished: true, call: frame.name }
      }
      // A call that ran and made no version leaves nothing.
      return ["tool_done", "tool_error"].includes(frame.activity_type) &&
        draft.call === frame.name &&
        !kept
        ? null
        : draft
    default:
      return draft
  }
}
