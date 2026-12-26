/** Opens a conversation by the name of its session, which stays when KT starts again. */

import { useConversationsStore } from "@/state/sessions/conversations"
import { openSaved } from "@/state/sessions/saved/openSaved"
import { tellNotResumed } from "@/state/resume/notResumed"
import { translate } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"

/**
 * Call `open(id)` with the id the session `name` runs under, and resume it before that when it
 * sleeps. Gives that id, null when it does not run; an ended one opens in History.
 */
export async function openTalk(name, open = () => {}) {
  const conversations = useConversationsStore()
  const find = () => conversations.rows.find((one) => one.saved_name === name)
  if (!find()) await conversations.fetchAll({ force: true })
  const row = find()
  if (!row) {
    openSaved({ key: name, label: name })
    return null
  }
  try {
    const id = await conversations.resume(row)
    if (id) open(id)
    return id
  } catch (error) {
    const lang = useLocaleStore().current || "en"
    tellNotResumed((key, params) => translate(lang, key, params), error)
    return null
  }
}
