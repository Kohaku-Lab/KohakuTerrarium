/** Status-line text for a tool call whose arguments are still streaming. */

import { formatBytes } from "@/features/chat/composer/chatAttachments"

const CANVAS_TOOLS = ["canvas", "show_app"]

/** ``"Writing for the canvas… 12.5 KB"`` for ``canvas``, ``"Writing <tool> arguments… …"`` otherwise; null without progress. */
export function toolArgsProgressLabel(progress, t) {
  if (!progress?.name) return null
  const size = formatBytes(progress.chars)
  return CANVAS_TOOLS.includes(progress.name)
    ? t("chat.writingCanvas", { size })
    : t("chat.writingTool", { tool: progress.name, size })
}
