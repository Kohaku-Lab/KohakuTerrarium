<template>
  <div v-if="creature.spawn" class="flex flex-col" :class="touch ? '' : 'gap-1.5'">
    <div v-if="creature.privileged" class="kt-text-caption text-warm-500" :class="touch ? 'px-4 py-2' : ''">{{ t("graph.team.livingFree", { n: creature.below }) }}</div>
    <SpawnRule :limits="limits" :labels="labels" :change="change" :touch="touch" />
    <FullBadge :creature="creature" :change="actions.setSpawnBudget" :touch="touch" wide class="self-start" :class="touch ? 'mx-4 my-2' : ''" />
  </div>
</template>

<script setup>
import { computed } from "vue"

import FullBadge from "@/features/graph/team/FullBadge.vue"
import SpawnRule from "@/features/graph/team/SpawnRule.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * How many creatures may live below one, to read and to change. A privileged
 * creature has no limit of its own: it shows what the ones it spawns follow.
 */
const props = defineProps({
  actions: { type: Object, required: true },
  creature: { type: Object, required: true },
  touch: { type: Boolean, default: false },
})

const { t } = useI18n()

const limits = computed(() => {
  const { limit, first, ratio } = props.creature.spawn
  return props.creature.privileged ? { first, ratio } : { limit }
})
const labels = computed(() => ({
  limit: t("graph.team.livingBelow", { n: props.creature.below }),
  first: t("graph.team.first"),
  ratio: t("graph.team.ratio"),
}))
const change = (values) => props.actions.setSpawnBudget(props.creature, values)
</script>
