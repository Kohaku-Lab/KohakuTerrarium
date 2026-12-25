<template>
  <div class="h-full min-h-0 flex flex-col" tabindex="-1" data-test="raise-chat" @focusin="focused = true" @focusout="focused = false">
    <ConfigNotes v-if="instance" v-slot="{ said }">
      <button v-if="mendText" type="button" class="kt-tap-around shrink-0 border-none bg-transparent p-0 text-iolite dark:text-iolite-light hover:underline" data-test="raise-mend-notes" @click="$emit('mend', said)">{{ mendText }}</button>
    </ConfigNotes>
    <div v-if="instance && tab" class="flex-1 min-h-0">
      <ChatColumn :strip="false" narrow :listening="listening"
        ><template #silent><slot name="silent" /></template
      ></ChatColumn>
    </div>
    <p v-else class="h-full flex items-center justify-center kt-text-caption text-warm-500">{{ t("studio.common.loading") }}</p>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, toRef, watch } from "vue"

import { useChatStore } from "@/features/chat/store/chat"
import ChatColumn from "@/features/chat/column/ChatColumn.vue"
import ConfigNotes from "@/features/session/ConfigNotes.vue"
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
  /** On the button that has mended what its config says and KT cannot use; "" for none. */
  mendText: { type: String, default: "" },
  /** Without a box of its own; the slot `silent` stands there until something was said. */
  listening: { type: Boolean, default: false },
})
defineEmits(["mend"])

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
