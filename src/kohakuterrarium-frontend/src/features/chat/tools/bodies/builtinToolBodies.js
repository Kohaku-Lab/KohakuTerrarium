/**
 * Built-in tool block bodies, used when no UI extension registered a
 * renderer for the tool; a package renderer for the same name wins.
 */

import { markRaw } from "vue"

import ChangeBody from "@/features/chat/tools/change/ChangeBody.vue"

import FilePreviewBody from "./FilePreviewBody.vue"

const FILE_PREVIEW = Object.freeze({ key: "builtin", component: markRaw(FilePreviewBody) })

export const BUILTIN_TOOL_BODIES = Object.freeze({
  write: FILE_PREVIEW,
  edit: FILE_PREVIEW,
  multi_edit: FILE_PREVIEW,
})

const CHANGE = Object.freeze({ key: "builtin", component: markRaw(ChangeBody) })

/**
 * The built-in body for a tool call that changed a file: its lines before and
 * after, or the whole new text in sessions that hold only that.
 */
export function builtinToolBody(call) {
  if (call?.resultMeta?.change) return CHANGE
  const body = BUILTIN_TOOL_BODIES[call?.name]
  const preview = call?.resultMeta?.canvas_preview
  return body && preview && preview.kind !== "image" ? body : null
}
