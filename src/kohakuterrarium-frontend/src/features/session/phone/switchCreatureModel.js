/**
 * Switch one creature of a v2 session to `selector`, record the canonical
 * model the backend accepted under both of the creature's chat keys, then
 * reload the instance. Both models become recently used ones. Returns the
 * canonical selector.
 */

import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { modelOfCreature } from "@/features/session/model/phone/phoneModel"
import { rememberModels } from "@/features/session/touch/pick/recentModels"
import { terrariumAPI } from "@/platform/api/api"

export async function switchCreatureModel(session, name, selector) {
  const sid = session.sessionId.value
  if (!sid || !name) throw Error("No creature to switch")
  const before = modelOfCreature(session.instance.value, session.chat, name)
  const res = await terrariumAPI.switchCreatureModel(sid, name, selector)
  const canonical = res?.model || selector
  const chat = session.chat
  for (const key of new Set([name, tabKeyFor(name, chat._rootSourceName)])) {
    chat.modelByTab[key] = { ...(chat.modelByTab[key] || {}), model: canonical, llmName: canonical }
  }
  rememberModels([canonical, before])
  await session.refresh()
  return canonical
}
