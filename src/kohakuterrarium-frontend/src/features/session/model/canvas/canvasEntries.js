/**
 * What the canvas lists: the session's pearls, then what the open conversation
 * put there without a record (inline UI, widgets, all of it when no session keeps it).
 */

import { artifactIcon } from "@/features/session/model/widgets/widgetData"
import { pearlIcon } from "@/features/canvas/cards/pearlText"
import { localKey } from "@/features/canvas/store/pearls"

const APP_RENDERER = "kt.app"

/** The path inside the session's artifacts that a served URL names, or "". */
function artifactOf(url) {
  const path = /^\/api\/sessions\/[^/]+\/artifacts\/([^?#]+)/.exec(url)?.[1] || ""
  try {
    return decodeURIComponent(path)
  } catch {
    return path
  }
}

/**
 * Whether a conversation item is a pearl the server lists: an app that has one, or
 * whose document the session keeps, an image the session keeps a copy of, and a
 * picture that is a version of a pearl.
 */
function isRecorded(item, { pearls, pictures, recorded, widget }) {
  if (item.type === "image" && pictures.has(artifactOf(item.content))) return true
  if (item.sourceId.startsWith("file:"))
    return recorded && item.content.startsWith("/api/sessions/")
  if (item.type !== "widget") return false
  if (pearls.some((pearl) => pearl.pearl_id === item.content)) return true
  const message = recorded ? widget(item.content) : null
  return message?.renderer === APP_RENDERER && !!message.spec?.document_url
}

/** `[{key, name, icon, pearl | local}]`, pearls first and newest first in each part. */
export function canvasEntries({ pearls = [], locals = [], recorded = false, widget = () => null }) {
  const pictures = new Set(
    pearls
      .filter((pearl) => pearl.kind === "image")
      .flatMap((pearl) => pearl.versions.map((version) => version.artifact)),
  )
  const context = { pearls, pictures, recorded, widget }
  const byTime = [...pearls].sort((a, b) => (b.latest.made_at || 0) - (a.latest.made_at || 0))
  return [
    ...byTime.map((pearl) => ({
      key: pearl.key,
      name: pearl.title,
      icon: pearlIcon(pearl.kind),
      pearl,
    })),
    ...locals
      .filter((item) => !isRecorded(item, context))
      .reverse()
      .map((item) => ({
        key: localKey(item.sourceId),
        name: item.name,
        icon: artifactIcon(item.type),
        local: item,
      })),
  ]
}
