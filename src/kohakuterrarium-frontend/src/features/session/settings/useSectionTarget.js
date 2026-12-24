/**
 * The creature a section of the session's settings is about: the one whose
 * conversation is open in chat, until the user picks another. It follows the
 * chat again when a different conversation is opened or the section is asked
 * for from the chat, and falls back when its creature leaves the session.
 */

import { computed, ref, watch } from "vue"

import { creatureNames, defaultTarget } from "@/features/session/model/settings/settingsModel"

export function useSectionTarget(session) {
  const pick = () =>
    defaultTarget(session.instance.value, session.chat.activeTab, session.chat._rootSourceName)
  const target = ref(pick())
  const names = computed(() => creatureNames(session.instance.value))
  const inChat = computed(() => {
    const { activeTab, _rootSourceName: root } = session.chat
    const name = activeTab === "root" && root ? root : activeTab
    return names.value.includes(name) ? name : null
  })
  watch(inChat, (name) => {
    if (name) target.value = name
  })
  watch(names, (list) => {
    if (!list.includes(target.value)) target.value = pick()
  })
  watch(
    () => session.settingsRequest?.value,
    () => (target.value = pick()),
  )
  return target
}
