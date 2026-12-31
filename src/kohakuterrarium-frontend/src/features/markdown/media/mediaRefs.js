/**
 * Host-neutral media reference helpers shared by both chat hosts. They live
 * inside ``public/chat`` so the shared Markdown graph stays self-contained
 * (no import escaping the public package boundary); ``features/canvas/store/artifacts.js``
 * re-exports the same single definitions for the Dashboard callers that still
 * import them by the older path.
 */

const ARTIFACT = /^\/api\/sessions\/[^/]+\/artifacts\/.+/
// What was given to an agent outside KT that manages it.
const GIVEN = /^\/api\/symbionts\/[^/]+\/files\/.+/

/** The canonical path of a same-origin URL that fits `pattern`, or an empty string. */
function pathLike(value, pattern) {
  if (typeof value !== "string") return ""
  const raw = value.trim()
  if (!raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) return ""
  try {
    const parsed = new URL(raw, "http://kt.local")
    if (parsed.origin !== "http://kt.local") return ""
    return pattern.test(parsed.pathname) ? parsed.pathname : ""
  } catch {
    return ""
  }
}

/** Return a canonical same-origin session-artifact URL, or an empty string. */
export const safeArtifactUrl = (value) => pathLike(value, ARTIFACT)

/** Whether a path names a network share, which loading would make the server connect to. */
const isNetworkShare = (path) => /^[\\/]{2}/.test(path)

/** Return the local path a ``file://`` media reference names, or an empty string. */
export function fileReferencePath(value) {
  if (typeof value !== "string" || !value.startsWith("file://")) return ""
  try {
    const parsed = new URL(value)
    if (parsed.protocol !== "file:" || (parsed.hostname && parsed.hostname !== "localhost"))
      return ""
    const path = decodeURIComponent(parsed.pathname)
    if (isNetworkShare(path)) return ""
    // Windows references arrive as file:///C:/... whose pathname keeps a leading slash.
    return /^\/[A-Za-z]:\//.test(path) ? path.slice(1) : path
  } catch {
    return ""
  }
}

const RAW_FILE_URL =
  /^\/api\/files\/raw\?path=([^&#\s]+)(?:&conversation=[^&#\s]+&speaker=[^&#\s]*)?$/

/** Whether `value` is an already-resolved raw file URL: ``mediaSourceUrl`` is idempotent over it. */
function isRawFileUrl(value) {
  const match = RAW_FILE_URL.exec(value)
  if (!match) return false
  try {
    return !isNetworkShare(decodeURIComponent(match[1].replace(/\+/g, " ")))
  } catch {
    return false
  }
}

/**
 * Return the same-origin URL a browser can load a media reference from.
 *
 * Session artifacts and files given to an agent outside KT have routes of their own; ``file://``
 * references (media a tool looked at rather than produced) load through
 * the raw file route. Anything else is not displayable and yields "".
 */
export function mediaSourceUrl(value) {
  const kept = safeArtifactUrl(value) || pathLike(value, GIVEN)
  if (kept) return kept
  if (isRawFileUrl(value)) return value
  const path = fileReferencePath(value)
  if (path) return `/api/files/raw?path=${encodeURIComponent(path)}`
  return ""
}

/**
 * Let the raw file URL `url` name the conversation that shows the file, so the
 * server reads it on the machine of that conversation. `scope` is
 * `{session, creature}`; any other URL stays as it is.
 */
export function inConversation(url, scope) {
  if (!scope?.session || !url.startsWith("/api/files/raw?path=") || url.includes("&conversation="))
    return url
  const speaker = encodeURIComponent(scope.creature || "")
  return `${url}&conversation=${encodeURIComponent(scope.session)}&speaker=${speaker}`
}

/** Whether `part` is a sound or a video. */
export const isRecording = (part) =>
  part?.type === "file" && /^(video|audio)\//.test(part.file?.mime || "")

/** Keep only pictures, sounds and videos backed by a displayable media reference; `shown` maps their URLs. */
export function safeMediaParts(parts, shown = (url) => url) {
  if (!Array.isArray(parts)) return []
  return parts.flatMap((part) => {
    if (part?.type === "image_url") {
      const url = shown(mediaSourceUrl(part.image_url?.url))
      return url ? [{ ...part, image_url: { ...part.image_url, url } }] : []
    }
    if (isRecording(part)) {
      const path = shown(mediaSourceUrl(part.file?.path))
      return path ? [{ ...part, file: { ...part.file, path } }] : []
    }
    return []
  })
}
