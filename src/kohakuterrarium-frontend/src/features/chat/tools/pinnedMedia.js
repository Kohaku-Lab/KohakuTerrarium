/**
 * Whether the pictures and videos of a tool call stay visible while its box is
 * closed. The tool's media policy decides; what the tool made a pearl of stands
 * in the pearl's card, where the layout draws cards (`carded`).
 */
export function isMediaPinned(call, carded) {
  if (call.resultMeta?.media?.pinned === false) return false
  return !(carded && call.resultMeta?.canvas_preview?.version_id)
}
