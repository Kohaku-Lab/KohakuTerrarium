/** The conversation of a loaded session inside Studio, for the component that shows it and all below it. */

import { computed, onMounted, onUnmounted, ref } from "vue"

import { useChatStore } from "@/features/chat/store/chat"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { creatureOfTab } from "@/state/sessions/members/creatures"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { setAppMode } from "@/state/tabs/useAppMode"
import { useInstancesStore } from "@/state/sessions/instances"
import { useTabsStore } from "@/state/tabs/tabs"
import { acquireScope, provideScope, releaseScope } from "@/platform/scope/useScope"

/**
 * What stands beside a chat (files, settings, a second conversation) opens in the
 * session's own tab. `tab` is the conversation that is shown, "" until the session is there, and
 * `creature` who answers in it, null for a channel; `show(name)` opens that of a creature, and
 * `load()` reads the session again.
 */
export function useRaiseSession(sessionId, focused = ref(false)) {
  const instances = useInstancesStore()
  const tabs = useTabsStore()

  provideScope(sessionId)
  acquireScope(sessionId)
  const chat = useChatStore(sessionId)
  const instance = ref(null)
  const tab = computed(() => {
    const creatures = instance.value?.creatures || []
    if (creatures.length > 1) return chat.activeTab || ""
    return creatures.length ? tabKeyFor(creatures[0].name, chat._rootSourceName) : ""
  })
  const creature = computed(() => creatureOfTab(instance.value, tab.value, chat._rootSourceName))
  function show(name) {
    if (instance.value?.creatures?.some((one) => one.name === name))
      chat.openTab(tabKeyFor(name, chat._rootSourceName))
  }

  async function load() {
    const loaded = await instances.fetchOne(sessionId)
    if (!loaded) return
    instance.value = loaded
    chat.initForInstance(loaded)
  }

  const ctx = createSessionV2({
    instance,
    instanceId: ref(sessionId),
    chat,
    focused,
    refresh: load,
  })
  function openInShell(more) {
    setAppMode("terrarium")
    return tabs.openSurface(sessionId, "chat", more)
  }
  // Of a team the conversations are side by side here; names are those of its files.
  ctx.showConversation = (key) =>
    instance.value?.creatures?.length > 1
      ? chat.openTab(key)
      : void openInShell({ initialTab: key })
  ctx.canRenameCreature = ctx.canRenameChannel = () => false
  for (const way of ["setTab", "openSettings", "openWidget", "openSide", "openSheet", "openAdd"])
    ctx[way] = (...args) => openInShell({ initialTab: tab.value, then: { way, args } })
  provideSessionV2(ctx)

  onMounted(load)
  onUnmounted(() => releaseScope(sessionId))
  return { instance, tab, creature, show, load }
}
