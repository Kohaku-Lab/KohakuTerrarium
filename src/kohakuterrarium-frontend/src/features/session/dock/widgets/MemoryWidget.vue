<template>
  <CreatureMemory :session="routingId" :creature="target" :revision="revision" :away="away" data-test="v2-widget-memory" />
</template>

<script setup>
import { computed } from "vue"

import CreatureMemory from "@/features/memory/CreatureMemory.vue"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { focusedCreature } from "@/features/session/model/widgets/widgetData"

/** The memory of the focused creature. */
defineProps({ mode: { type: String, default: "widget" } })

const ctx = useSessionV2()
const { chat } = ctx
const routingId = computed(() => ctx.instance.value?.id || ctx.sessionId.value || "")
const target = computed(() => {
  const name = focusedCreature(ctx.instance.value, chat.activeTab, chat._rootSourceName) || ""
  return ctx.instance.value?.creatures?.some((c) => c.name === name) ? name : ""
})
const away = computed(() => chat.machineAwayAt?.(tabKeyFor(target.value, chat._rootSourceName)) || "")
// Who else is in the graph decides whether there is a team to share a note with.
const revision = computed(() => `${chat.memoryRevision}:${ctx.instance.value?.creatures?.length || 0}`)
</script>
