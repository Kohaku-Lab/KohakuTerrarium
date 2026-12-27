/**
 * Which card shows a recorded picture, for records of calls and cards that do not
 * name each other: the two hold the same stored file.
 */

/** Whether this event is the user deleting a pearl, which is no version of it. */
export const isPearlDeletion = (evt) => evt.change?.kind === "deleted"

/** Whether this event is the user taking back such a deletion. */
export const isPearlReturn = (evt) => evt.change?.kind === "returned"

/** Where a pearl's card shows its picture: "chat" when the message itself does. */
export function cardSurface(evt) {
  const generated = /^generated_(images|videos)\//.test(evt.artifact || "")
  if (generated && evt.change?.kind === "edited") return "chat"
  return evt.surface || "canvas"
}

/** Keeps the versions of one replay by their file. */
export function pictureCards() {
  const versions = new Map()
  return {
    add(evt) {
      if (evt.kind === "image" && evt.artifact) versions.set(evt.artifact, evt.version_id)
    },
    /** `preview` of a call with the version whose card shows its picture, if there is one. */
    named(preview) {
      if (preview?.kind !== "image" || preview.version_id) return preview
      const version = versions.get(storedFile(preview.content))
      return version ? { ...preview, version_id: version } : preview
    },
  }
}

function storedFile(url) {
  const path = String(url || "").split("/artifacts/")[1] || ""
  try {
    return decodeURIComponent(path)
  } catch {
    return path
  }
}
