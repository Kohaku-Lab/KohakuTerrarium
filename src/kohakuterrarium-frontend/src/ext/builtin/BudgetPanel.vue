<template>
  <div class="p-3 flex flex-col gap-2 kt-text-caption" data-test="budget-panel">
    <div v-if="!owner.state.value?.configured" class="text-warm-400">{{ t("budget.noLimits") }}</div>
    <template v-else>
      <div v-for="axis in axes" :key="axis.name" class="flex flex-col gap-1" :data-axis="axis.name">
        <div class="flex items-center justify-between">
          <span class="font-medium text-warm-700 dark:text-warm-300">{{ t(`budget.axis.${axis.name}`) }}</span>
          <span class="font-mono text-warm-500">{{ format(axis, axis.used) }} / {{ axis.hard ? format(axis, axis.hard) : "∞" }}</span>
        </div>
        <el-progress :percentage="percent(axis)" :status="axis.last_alarm === 'hard' || axis.last_alarm === 'crash' ? 'exception' : axis.last_alarm === 'soft' ? 'warning' : ''" :show-text="false" />
        <span v-if="axis.name === 'cost' && team" class="text-warm-500" data-test="own-and-team">{{ ownAndTeam(axis) }}</span>
      </div>
      <div v-if="owner.state.value.bud_of" class="text-warm-500" data-test="bud-of">{{ t("budget.budOf", { name: owner.state.value.bud_of }) }}</div>
      <div v-if="owner.state.value.buds?.length" class="text-warm-500" data-test="buds">{{ t("budget.buds", { names: owner.state.value.buds.join(", ") }) }}</div>
      <div v-for="why in owner.state.value.uncounted" :key="why" class="text-warm-500" :data-uncounted="why">{{ t(`budget.uncounted.${why}`) }}</div>
      <div v-if="owner.state.value.whole_turns" class="text-warm-500" data-test="budget-whole-turns">{{ t("budget.wholeTurns") }}</div>
      <div v-if="owner.state.value.hard_walled" class="text-coral">{{ t("budget.blocked") }}</div>
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useOwner } from "@/ext/sdk/index"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const owner = useOwner()

const axes = computed(() => Object.values(owner.state.value?.axes || {}))

const team = computed(() => owner.state.value?.team || 0)

function ownAndTeam({ used }) {
  const [own, below] = [Math.max(0, used - team.value), team.value].map((v) => dollars(v))
  return t("budget.ownAndTeam", { own, team: below, who: owner.state.value.who })
}

const dollars = (value) => value.toFixed(value && value < 0.1 ? 4 : 2)

function percent(axis) {
  if (!axis.hard) return 0
  return Math.min(100, Math.round((axis.used / axis.hard) * 100))
}

function format({ name }, value) {
  if (name === "cost") return `$${dollars(value)}`
  return Number.isInteger(value) ? String(value) : Number(value).toFixed(1)
}
</script>
