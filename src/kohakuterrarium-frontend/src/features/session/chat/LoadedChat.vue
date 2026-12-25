<template>
  <div class="h-full min-h-0" tabindex="-1" data-test="raise-chat" @focusin="focused = true" @focusout="focused = false">
    <ChatColumn v-if="instance && tab" :strip="false" narrow />
    <p v-else class="h-full flex items-center justify-center kt-text-caption text-warm-500">{{ t("studio.common.loading") }}</p>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, toRef, watch } from "vue"

import { useChatStore } from "@/features/chat/store/chat"
import ChatColumn from "@/features/chat/column/ChatColumn.vue"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { acquireScope, provideScope, releaseScope } from "@/platform/scope/useScope"

/**
 * The conversation of a loaded session on a page of another app: Studio. What stands beside a chat (files,
 * settings, a second conversation) opens in the session's own tab.
 */
const props = defineProps({
  sessionId: { type: String, required: true },
  /** Another one after the session was loaded again. */
  revision: { type: String, default: "" },
})

const { t } = useI18n()
const instances = useInstancesStore()
const tabs = useTabsStore()

provideScope(props.sessionId)
acquireScope(props.sessionId)
const chat = useChatStore(props.sessionId)
const instance = ref(null)
const focused = ref(false)
const tab = computed(() => (instance.value?.creatures?.length ? tabKeyFor(instance.value.creatures[0].name, chat._rootSourceName) : ""))

const ctx = createSessionV2({ instance, instanceId: toRef(props, "sessionId"), chat, focused, refresh: () => load() })
function openInShell(more) {
  setAppMode("terrarium")
  return tabs.openSurface(ctx.sessionId.value, "chat", more)
}
ctx.showConversation = (key) => void openInShell({ initialTab: key })
for (const way of ["setTab", "openSettings", "openWidget", "openSide", "openSheet", "openAdd"]) ctx[way] = (...args) => openInShell({ initialTab: tab.value, then: { way, args } })
provideSessionV2(ctx)

async function load() {
  const loaded = await instances.fetchOne(props.sessionId)
  if (!loaded) return
  instance.value = loaded
  chat.initForInstance(loaded)
}

watch(
  () => props.revision,
  () => void load(),
)
onMounted(load)
onUnmounted(() => releaseScope(props.sessionId))
</script>
