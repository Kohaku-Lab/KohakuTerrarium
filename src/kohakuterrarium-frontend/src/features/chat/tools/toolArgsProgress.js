/** Status-line text for a tool call whose arguments are still streaming. */

import { formatBytes } from "@/features/chat/composer/chatAttachments"

const CANVAS_TOOLS = ["canvas", "show_app"]

/**
 * ``"Writing for the canvas… 12.5 KB"`` for ``canvas``, ``"Writing sort.py… line 40"``
 * for a file, ``"Writing <tool> arguments… …"`` otherwise; null without progress.
 */
export function toolArgsProgressLabel(progress, t) {
  if (!progress?.name) return null
  const size = formatBytes(progress.chars)
  if (CANVAS_TOOLS.includes(progress.name)) return t("chat.writingCanvas", { size })
  const file = String(progress.file || "")
    .split(/[\\/]/)
    .pop()
  if (file && progress.lines) return t("chat.writingFileLine", { file, n: progress.lines })
  return file
    ? t("chat.writingFile", { file })
    : t("chat.writingTool", { tool: progress.name, size })
}
