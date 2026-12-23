<template>
  <section class="kt-v2-edge flex-1 min-w-0 min-h-0 flex flex-col border-l" data-test="v2-second-column" @pointerdown.capture="ctx.secondFocused.value = true" @focusin="ctx.secondFocused.value = true">
    <ColumnHead :tab-key="ctx.chat.secondTab" closable @close="$emit('close')" />
    <ChatColumn class="flex-1 min-h-0" second :strip="false" />
  </section>
</template>

<script setup>
import ChatColumn from "@/components/session-v2/chat/ChatColumn.vue"
import ColumnHead from "@/components/session-v2/chat/ColumnHead.vue"
import { useSessionV2 } from "@/components/session-v2/model/sessionContext"

/** The second conversation of the session, with its own transcript and composer. */
defineEmits(["close"])

const ctx = useSessionV2()
</script>
