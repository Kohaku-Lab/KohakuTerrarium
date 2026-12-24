<template>
  <div class="h-full flex flex-col min-h-0" data-test="v2-side-graph">
    <GraphSurface v-if="sessionId" class="flex-1 min-h-0" :store-key="`v2:${sessionId}`" :session-id="sessionId" lock-session />
    <div v-else class="flex-1 flex items-center justify-center kt-text-caption text-warm-400">{{ t("side.graph.none") }}</div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import GraphSurface from "@/features/graph/GraphSurface.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"

/** The session's live graph beside the chat, locked to this session. */
defineProps({ payload: { type: Object, default: () => ({}) } })

const ctx = useSessionV2()
const t = useV2T()
const sessionId = computed(() => ctx.sessionId.value || null)
</script>
