<template>
  <CreatureMemory :session="routingId" :creature="target" :revision="chat.memoryRevision" data-test="v2-widget-memory" />
</template>

<script setup>
import { computed } from "vue"

import CreatureMemory from "@/components/memory/CreatureMemory.vue"
import { useSessionV2 } from "@/components/session-v2/model/sessionContext"
import { focusedCreature } from "@/components/session-v2/model/widgets/widgetData"

/** The memory of the focused creature. */
defineProps({ mode: { type: String, default: "widget" } })

const ctx = useSessionV2()
const { chat } = ctx
const routingId = computed(() => ctx.instance.value?.id || ctx.sessionId.value || "")
const target = computed(() => focusedCreature(ctx.instance.value, chat.activeTab, chat._rootSourceName) || "")
</script>
