<template>
  <button v-if="creature.full && giveRoom" class="nodrag inline-flex items-center gap-1 shrink-0 rounded bg-amber/15 text-amber-shadow dark:text-amber-light whitespace-nowrap hover:bg-amber/30 disabled:opacity-50" :class="touch ? 'h-11 px-3 kt-text-body' : 'h-[18px] px-1.5 kt-graph-text-line'" :title="`${t('graph.team.fullHint', { used: creature.below })} ${label}`" :disabled="busy" data-test="spawn-more" @click.stop="more" @dblclick.stop>
    <span>{{ t("graph.team.full", { used: creature.below, limit: creature.spawn.limit }) }}</span>
    <span v-if="wide" class="font-medium">· {{ label }}</span>
    <span v-else class="font-medium">+{{ creature.spawn.limit }}</span>
  </button>
</template>

<script setup>
import { computed, inject, ref } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** Says that a creature may have no more creatures below it; a click doubles the number. */
const props = defineProps({
  creature: { type: Object, required: true },
  // Changes the limits of a creature; without it, what the graph around provides.
  change: { type: Function, default: null },
  wide: { type: Boolean, default: false },
  touch: { type: Boolean, default: false },
})

const { t } = useI18n()
const busy = ref(false)
const provided = inject("ktGraphSpawnBudget", null)
const giveRoom = computed(() => props.change || provided)
const label = computed(() => t("graph.team.giveMore", { n: props.creature.spawn.limit }))

async function more() {
  busy.value = true
  try {
    await giveRoom.value(props.creature, { limit: props.creature.spawn.limit * 2 })
  } finally {
    busy.value = false
  }
}
</script>
