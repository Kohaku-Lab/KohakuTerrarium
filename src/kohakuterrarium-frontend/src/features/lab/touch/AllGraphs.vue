<template>
  <div class="kt-v2 kt-tap kt-v2-canvas h-full min-h-0 overflow-y-auto overscroll-contain px-3.5 py-3 flex flex-col gap-3" data-test="all-graphs">
    <p v-if="!sessions.length" class="m-0 py-6 text-center text-sm text-warm-600 dark:text-warm-400">{{ live.error || t(live.loading ? "touch.session.loading" : "touch.graph.noSession") }}</p>
    <button v-for="session in sessions" :key="session.id" type="button" class="kt-v2-line kt-v2-panel shrink-0 border rounded-xl text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`all-graph-${session.id}`" @click="tabs.openSurface(session.id, 'chat', { config_name: session.name })">
      <span class="flex items-center gap-3 px-3.5 py-2.5">
        <SessionJar :creatures="session.creatures" />
        <span class="flex-1 min-w-0">
          <span class="block truncate text-[15.5px] leading-[21px] font-semibold text-warm-800 dark:text-warm-100">{{ titleOf(session) }}</span>
          <span class="block truncate text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">{{ under(session) }}</span>
        </span>
      </span>
      <span v-if="session.edges.length" class="block h-[132px] px-2 pb-2"><LabMiniGraph :session="session" :width="330" /></span>
    </button>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted } from "vue"

import { buildSessions } from "@/features/lab/model/labSessions"
import LabMiniGraph from "@/features/lab/shared/LabMiniGraph.vue"
import SessionJar from "@/features/lab/touch/SessionJar.vue"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/** Every running session with its small graph, on a phone; a tap opens the session. */
const { t } = useI18n()
const live = useGraphLiveStore()
const tabs = useTabsStore()
const conversations = useConversationsStore()
const sessions = computed(() => buildSessions(live.model))
const under = (session) => {
  const names = session.creatures.map((c) => c.name).join(", ")
  return names === titleOf(session) ? session.creatures[0].model : names
}
const titleOf = (session) => conversations.liveRows.find((row) => row.runtime_id === session.id)?.title || session.name

onMounted(() => live.acquire())
onBeforeUnmount(() => live.release())
</script>
