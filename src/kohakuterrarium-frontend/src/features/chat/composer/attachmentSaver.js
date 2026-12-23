/** Saving attached files that are too big for a message in a creature's working folder. */

import { filesAPI } from "@/platform/api/api"

// Where a file went already, so that sending again after a failure saves it once.
const saved = new WeakMap()

/** `saveFile` for `buildMessageParts`; null for a channel, which has no folder of its own. */
export function attachmentSaver(chat, tab) {
  const session = chat._instanceGraphId || chat._instanceId
  if (!session || !tab || tab.startsWith("ch:")) return null
  const owner = `${session}/${tab}`
  return async (file) => {
    const known = saved.get(file)
    if (known?.owner === owner) return known.path
    const { path } = await filesAPI.saveAttachment({ session, creature: tab }, file)
    saved.set(file, { owner, path })
    return path
  }
}
