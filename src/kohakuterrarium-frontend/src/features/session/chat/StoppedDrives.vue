<template>
  <div v-if="shown.length" class="flex flex-col gap-2" data-test="chat-stopped-drives">
    <StoppedDrive v-for="item in shown" :key="item.key" :session-id="item.sessionId" :drive="item.drive" @deciding="deciding = $event ? item : null" @decided="decided" />
  </div>
</template>

<script setup>
import { computed, nextTick, shallowRef } from "vue"

import StoppedDrive from "@/features/drives/StoppedDrive.vue"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useWaiting } from "@/features/shell/waiting/useWaiting"

/** At the end of a conversation: the drives of its creature that stopped and need the user. */
const props = defineProps({ tabKey: { type: String, default: null } })
const emit = defineEmits(["decided"])

const { chat, sessionId } = useSessionV2()
const waiting = useWaiting()
/** The one the user decides about; it stays until that is done. */
const deciding = shallowRef(null)
const who = computed(() => creatureNameFor(props.tabKey, chat._rootSourceName))
const shown = computed(() => {
  const stopped = waiting.all.value.filter((item) => item.drive && item.row.is_live && item.sessionId === sessionId.value && item.who === who.value)
  const kept = deciding.value
  return kept && !stopped.some((item) => item.key === kept.key) ? [...stopped, kept] : stopped
})

async function decided(id) {
  waiting.decided(id)
  await nextTick()
  emit("decided")
}
</script>
