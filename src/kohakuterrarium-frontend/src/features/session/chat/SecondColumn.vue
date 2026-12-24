<template>
  <section class="kt-v2-edge flex-1 min-w-0 min-h-0 flex flex-col border-l" data-test="v2-second-column" @pointerdown.capture="ctx.secondFocused.value = true" @focusin="ctx.secondFocused.value = true">
    <ColumnHead :tab-key="ctx.chat.secondTab" closable :members-shown="membersOpen" @close="$emit('close')" @members="membersOpen = !membersOpen" />
    <div class="flex-1 min-h-0 relative">
      <ChatColumn ref="column" second :strip="false" />
      <MembersPanel v-if="channel && membersOpen" class="absolute inset-y-0 right-0 z-20 shadow-lg" :channel="channel" @hide="membersOpen = false" />
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import MembersPanel from "@/features/room/members/MembersPanel.vue"
import { channelOf } from "@/features/room/model/rows"
import ChatColumn from "@/features/session/chat/ChatColumn.vue"
import ColumnHead from "@/features/session/chat/ColumnHead.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"

/** The second conversation of the session, with its own transcript and composer; the members of a channel open over it. */
defineEmits(["close"])

const ctx = useSessionV2()
const channel = computed(() => channelOf(ctx.chat.secondTab))
const membersOpen = ref(false)
const column = ref(null)
defineExpose({ column })
</script>
