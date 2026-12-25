/** The conversation of a loaded session inside Studio, for the component that shows it and all below it. */

import { computed, onMounted, onUnmounted, ref } from "vue"

import { useChatStore } from "@/features/chat/store/chat"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { acquireScope, provideScope, releaseScope } from "@/platform/scope/useScope"

/**
 * What stands beside a chat (files, settings, a second conversation) opens in the
 * session's own tab. `tab` is "" until the session is there; `load()` reads it again.
 */
export function useRaiseSession(sessionId, focused = ref(false)) {
  const instances = useInstancesStore()
  const tabs = useTabsStore()

  provideScope(sessionId)
  acquireScope(sessionId)
  const chat = useChatStore(sessionId)
  const instance = ref(null)
  const tab = computed(() =>
    instance.value?.creatures?.length
      ? tabKeyFor(instance.value.creatures[0].name, chat._rootSourceName)
      : "",
  )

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
  ctx.showConversation = (key) => void openInShell({ initialTab: key })
  for (const way of ["setTab", "openSettings", "openWidget", "openSide", "openSheet", "openAdd"])
    ctx[way] = (...args) => openInShell({ initialTab: tab.value, then: { way, args } })
  provideSessionV2(ctx)

  onMounted(load)
  onUnmounted(() => releaseScope(sessionId))
  return { instance, tab, load }
}
