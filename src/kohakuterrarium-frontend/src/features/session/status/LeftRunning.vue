<template>
  <section v-if="rows.length" data-test="left-running">
    <h3 class="m-0 px-4 pt-3 pb-1 kt-text-caption font-semibold text-warm-600 dark:text-warm-400">{{ t("left.title") }}</h3>
    <div v-for="row in rows" :key="row.id" class="kt-v2-line flex items-center gap-3 pl-4 pr-3 py-2 border-b last:border-b-0" :data-test="`left-${row.id}`">
      <span class="i-carbon-terminal text-warm-500 shrink-0" :class="{ 'opacity-50': row.ended }" />
      <span class="flex-1 min-w-0">
        <span class="block truncate kt-text-body font-mono text-warm-800 dark:text-warm-100" :title="row.command">{{ firstLine(row.command) }}</span>
        <span class="block kt-text-caption text-warm-600 dark:text-warm-400"
          >{{ whose(row) }} · {{ elapsedLabel(row.since * 1000, row.endedAt || now) }}<template v-if="row.node !== home"> · {{ row.node }}</template></span
        >
      </span>
      <StopOne :row="{ ended: row.ended, cancelling: ending === row.id }" class="kt-v2-b h-7 px-3 left-end rounded-lg border kt-text-body" :data-test="`left-end-${row.id}`" @stop="still.guard(() => end(row))" />
    </div>
    <p v-if="left.error.value" class="m-0 px-4 py-1 kt-text-caption text-coral" role="alert">{{ left.error.value }}</p>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { useSessionV2 } from "@/features/session/model/sessionContext"
import StopOne from "@/features/session/status/StopOne.vue"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { elapsedLabel } from "@/platform/time/elapsedLabel"

/** What commands left running and whose it is, also of creatures that are gone; `left` comes from `useLeftRunning`, `rows` are its rows as the `still` (`useStandStill`) of the place keeps them. */
const props = defineProps({ left: { type: Object, required: true }, rows: { type: Array, required: true }, still: { type: Object, required: true } })

const ctx = useSessionV2()
const t = useV2T()
const ending = ref("")
const now = ref(Date.now())
const home = computed(() => ctx.instance.value?.home_node || "_host")
let clock = 0

const firstLine = (command) => command.split("\n").find((line) => line.trim()) || command

function whose({ creature, here, open }) {
  if (here) return creature
  return t(open ? "left.gone" : "left.closed", { name: creature })
}

async function end(row) {
  ending.value = row.id
  await props.left.end(row)
  ending.value = ""
}

onMounted(() => (clock = setInterval(() => (now.value = Date.now()), 1000)))
onBeforeUnmount(() => clearInterval(clock))
</script>

<style scoped>
@media (pointer: coarse) {
  .left-end {
    min-height: 44px;
  }
}
</style>
