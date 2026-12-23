<template>
  <WidgetSurfaceList :store="ctx.chat" :tab="ctx.chat.activeTab || ''" surface="side-panel" :focus-id="payload?.eventId || ''" data-test="v2-side-widgets" />
</template>

<script setup>
import WidgetSurfaceList from "@/features/chat/widgets/WidgetSurfaceList.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"

/** Side-panel widgets of the focused chat; `payload.eventId` highlights one. */
defineProps({ payload: { type: Object, default: () => ({}) } })

const ctx = useSessionV2()
</script>
