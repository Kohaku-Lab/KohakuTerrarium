<template>
  <div v-if="shown.length" class="kt-v2-read px-[var(--kt-side,1rem)] pt-5 pb-3" data-test="room-screens">
    <ScreenCard v-for="one in shown" :key="`${one.creature}/${one.place}`" :creature="one.creature" :place="one.place" />
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import ScreenCard from "@/features/chat/tools/screen/ScreenCard.vue"
import { placeOf, useScreenLink, worksAtScreen } from "@/features/chat/tools/screen/screenLink"
import { useRoom } from "@/features/chat/room/room"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { isCreatureBusy } from "@/state/sessions/members/creatures"

/** The screens that creatures of the room work at in their running turns, at the end of the room. */
const emit = defineEmits(["shown"])

const { chat } = useSessionV2()
const link = useScreenLink()
const room = useRoom()
/** `{ key, creature, place }` of each screen used since its creature began to work. */
const used = ref([])

const calls = computed(() => {
  const members = new Map(room.members.value.map((member) => [member.key, member.name]))
  return Object.values(chat.runningJobs || {})
    .filter((job) => members.has(job.tab) && worksAtScreen(job))
    .map((job) => ({ key: job.tab, creature: members.get(job.tab), place: link.named(placeOf(job), members.get(job.tab)) }))
})
const shown = computed(() => used.value.filter((one) => isCreatureBusy(chat, one.key)))

watch(
  calls,
  (running) => {
    const kept = used.value.filter((one) => isCreatureBusy(chat, one.key))
    const fresh = running.filter((one, i) => [...kept, ...running.slice(0, i)].every((other) => other.key !== one.key || other.place !== one.place))
    if (fresh.length || kept.length !== used.value.length) used.value = [...kept, ...fresh]
  },
  { immediate: true },
)
watch(
  () => shown.value.length,
  (count, before) => count > before && emit("shown"),
  { flush: "post" },
)
</script>
