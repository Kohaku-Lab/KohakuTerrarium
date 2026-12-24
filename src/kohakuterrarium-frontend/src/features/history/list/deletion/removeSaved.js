import { keepText, readTexts } from "@/features/canvas/waiting/waitingTexts"
import { dropDrafts } from "@/features/session/chat/drafts"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"

/** Delete the session kept as `name`, what this browser keeps of it and its tabs; returns the server's answer. */
export async function removeSaved(name, artifacts) {
  const done = await sessionAPI.delete(name, { artifacts })
  for (const key of Object.keys(readTexts(name))) keepText(name, key, null)
  dropDrafts(name)
  useTabsStore().closeDeleted(name)
  return done
}
