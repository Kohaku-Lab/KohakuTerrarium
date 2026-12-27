<template>
  <div class="h-full flex flex-col overflow-hidden">
    <!-- Compact live-status header — folds the live-only data (running
         jobs, live token counts, ctx%) onto the viewer frame. -->
    <InspectorHeader :target="target" :instance="instance" :session-name="sessionName" />

    <!-- The Inspect surface IS the session-history-viewer, bound to the
         LIVE session id: same Overview / Trace / Conversation / Cost tabs
         a saved session gets, for the running session (UXI-01). -->
    <div class="flex-1 min-h-0 overflow-hidden">
      <SessionViewerPage v-if="sessionName" :key="sessionName" :session-name-prop="sessionName" :live="true" />
      <div v-else class="p-4 text-warm-400 italic kt-text-body">{{ t("shell.watch.noSession") }}</div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, provide, watch } from "vue"

import { provideViewOwner } from "@/features/chat/widgets/view/views"
import InspectorHeader from "@/features/shell/tabs/kinds/inspector/InspectorHeader.vue"
import { useLivePulse } from "@/features/shell/tabs/kinds/inspector/useLivePulse"
import { LIVE_WORK } from "@/features/history/viewer/liveWork"
import SessionViewerPage from "@/features/history/viewer/pages/SessionViewerPage.vue"
import { provideScope } from "@/platform/scope/useScope"
import { useChatStore } from "@/features/chat/store/chat"
import { useI18n } from "@/platform/i18n/i18n"
import { useInstancesStore } from "@/state/sessions/instances"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { useStatusStore } from "@/state/sessions/status"
import { sessionKind } from "@/platform/ws/serverChanges/poller"

const props = defineProps({ tab: { type: Object, required: true } })

const target = computed(() => props.tab.target)
const instances = useInstancesStore()
const { t } = useI18n()
const instance = computed(() => instances.list.find((i) => i.id === target.value) ?? null)

// Scope so the header + embedded viewer resolve this target's stores.
provideScope(target.value)
// Views mounted in this live inspector (the Trace tab) belong to this chat scope.
provideViewOwner(target.value)

// Open the live feed so the header's jobs / tokens update.
// Pass the scope explicitly (Vue's inject doesn't see a same-component
// provide). initForInstance short-circuits when already bound, so an
// inspector alongside a chat tab reuses the live WS.
const chat = useChatStore(target.value)

// An active session already persists a store the history-viewer reads by
// name; ``instance.id`` (= session_id) IS that name.
const sessionName = computed(() => instance.value?.session_id || target.value)

// The embedded viewer reads the record of the session, not the live feed, so it
// is told to read on as the session goes on.
const detail = useSessionDetailStore(sessionName.value)
watch(instance, (one) => (detail.runs = Boolean(one)), { immediate: true })
const status = useStatusStore(target.value)
const creatureWorks = (name) => Boolean(chat.processingByTab?.[name] || (name === chat._rootSourceName && chat.processingByTab?.root))
provide(LIVE_WORK, creatureWorks)
useLivePulse({
  news: () => {
    let count = 0
    for (const rows of Object.values(chat.messagesByTab || {})) count += rows?.length || 0
    return [count, detail.runs, detail.misses, chat.anyProcessing, chat.wsStatus, status.jobCount, status.recentEvents.at(-1)?.ts].join("|")
  },
  works: () => chat.anyProcessing || status.hasRunningJobs,
  kinds: () => [sessionKind(sessionName.value)],
  read: (settled) => detail.refresh({ whole: settled }),
})

// The list names no creatures, and the chat of this scope needs them.
async function ensureFeed() {
  const id = target.value
  let inst = instance.value
  if (!inst?.creatures?.length) {
    try {
      inst = await instances.fetchOne(id)
    } catch {
      /* swallow — instance may not exist; UI degrades gracefully */
    }
  }
  if (inst?.creatures?.length && !closed && id === target.value) chat.initForInstance(inst)
}
let closed = false
onUnmounted(() => (closed = true))
onMounted(ensureFeed)
watch(target, ensureFeed)
</script>
