<template>
  <div class="kt-graph-chat outline-none" tabindex="-1" data-test="graph-node-chat" @focusin="focused = true" @focusout="focused = false">
    <p v-if="sample" class="kt-graph-chat-note">{{ t("graph.chat.sample") }}</p>
    <ChatColumn v-else-if="instance && tab" :tab="tab" :text-place="textPlace" :strip="false" narrow few-rows :figure-size="figurePx" />
    <p v-else class="kt-graph-chat-note">{{ loading ? t("graph.chat.loading") : t("graph.chat.unavailable") }}</p>
  </div>
</template>

<script setup>
import { computed, inject, onBeforeUnmount, onMounted, onUnmounted, ref, toRef, watch } from "vue"

import { useChatStore } from "@/features/chat/store/chat"
import { sizeInNode } from "@/features/looks/graph/standing"
import ChatColumn from "@/features/session/chat/ChatColumn.vue"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useInstancesStore } from "@/state/sessions/instances"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { acquireScope, provideScope, releaseScope } from "@/platform/scope/useScope"
import { createChangePoller, sessionKind } from "@/platform/ws/serverChanges/poller"

/**
 * The conversation of a creature, or the room of a channel, outside its session: in an
 * opened node, or in the team of a Gems. All opened nodes of a session read one chat store, each its own
 * conversation of it. Pages, dialogs and what stands beside a chat belong to
 * the session and open there. Esc stops an answer while the focus is in here.
 */
const props = defineProps({
  sessionId: { type: String, required: true },
  creature: { type: Object, default: null },
  channel: { type: Object, default: null },
  sample: { type: Boolean, default: false },
  /** Size of the opened node. */
  box: { type: Object, default: null },
  /** The place whose text size it has. */
  textPlace: { type: String, default: "graphChat" },
})

const { t } = useI18n()
const instances = useInstancesStore()
const tabs = useTabsStore()

provideScope(props.sessionId)
acquireScope(props.sessionId)
const chat = useChatStore(props.sessionId)
const instance = ref(null)
const loading = ref(true)
const focused = ref(false)
const zoom = inject("ktGraphZoom", ref(1))
const figurePx = computed(() => sizeInNode(props.box, zoom.value))

const tab = computed(() => (props.channel ? `ch:${props.channel.name}` : tabKeyFor(props.creature.name, chat._rootSourceName)))

const ctx = createSessionV2({ instance, instanceId: toRef(props, "sessionId"), chat, focused, refresh: () => load() })
ctx.showConversation = (key) => {
  if (chat.landing?.tab !== key) chat.landing = { tab: key }
  chat.openTab(key)
  void tabs.openSurface(ctx.sessionId.value, "chat", { initialTab: key })
}
for (const way of ["setTab", "openSettings", "openWidget", "openSide", "openSheet", "openAdd"]) ctx[way] = (...args) => tabs.openSurface(ctx.sessionId.value, "chat", { initialTab: tab.value, then: { way, args } })
provideSessionV2(ctx)

async function load() {
  if (props.sample) return
  try {
    const loaded = await instances.fetchOne(props.sessionId)
    instance.value = loaded || null
    if (!loaded) return
    const same = chat._instanceId === loaded.id || chat._instanceId === loaded.graph_id
    if (chat._instanceId && !same) chat.resetForRouteSwitch()
    chat.initForInstance(loaded)
  } finally {
    loading.value = false
  }
}

let release = null
watch(
  () => instance.value && tab.value,
  (key) => {
    release?.()
    release = key ? chat.showTab(key) : null
  },
)

let poll = null
onMounted(() => {
  void load()
  if (props.sample) return
  poll = createChangePoller(sessionKind(props.sessionId), () => load(), 5000)
  poll.start()
})
onBeforeUnmount(() => release?.())
onUnmounted(() => {
  poll?.stop()
  releaseScope(props.sessionId)
})
</script>

<style>
.kt-graph-chat {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.kt-graph-chat > :first-child {
  flex: 1;
  min-height: 0;
}
.kt-graph-chat-note {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1rem;
  font-size: var(--kt-fs-caption);
  text-align: center;
  color: var(--kt-color-warm-500);
}
</style>
