<template>
  <div v-if="rows.length" class="flex flex-col" :class="touch ? '' : 'gap-1.5'">
    <label v-for="row in rows" :key="row.key" class="flex items-center gap-2" :class="touch ? 'kt-v2-line min-h-14 pl-4 pr-3 py-1.5 border-b text-[15.5px] text-warm-800 dark:text-warm-100' : 'text-xs text-warm-500'">
      <span class="flex-1 min-w-0">{{ row.label }}</span>
      <select :key="nonce" class="input-field shrink-0 !w-auto" :class="touch ? 'h-11 px-3 text-sm' : 'h-7 !py-0 !px-2 text-xs'" :value="row.value" :disabled="busy" :data-test="`spawn-${row.key}`" @change="change(row.key, $event.target.value)">
        <option v-for="option in row.options" :key="option" :value="option">{{ option === UNLIMITED ? t("graph.team.unlimited") : option }}</option>
      </select>
    </label>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { descendantsOf } from "@/utils/graph/data/model"
import { useI18n } from "@/utils/i18n"

/**
 * How far a creature's team may grow, to read and to change: the generations
 * it may still spawn (a privileged one: what each new creature starts with),
 * and how many may live below it, which the topmost creature of a line decides.
 */
const props = defineProps({
  model: { type: Object, required: true },
  actions: { type: Object, required: true },
  creature: { type: Object, required: true },
  touch: { type: Boolean, default: false },
})

const UNLIMITED = "unlimited"
const { t } = useI18n()
const busy = ref(false)
const nonce = ref(0)

const asOption = (limit) => (limit === null ? UNLIMITED : String(limit))

function options(offered, limit) {
  const numbers = new Set(limit === null ? offered : [...offered, limit])
  return [...[...numbers].sort((a, b) => a - b).map(String), UNLIMITED]
}

const rows = computed(() => {
  const { creature } = props
  if (creature.generations === undefined || !creature.spawn) return []
  const generations = creature.privileged ? creature.spawn.child_generations : creature.generations
  const found = [
    {
      key: "generations",
      label: t(creature.privileged ? "graph.team.newStartWith" : "graph.team.generationsLeft"),
      value: asOption(generations),
      options: options([0, 1, 2, 3, 5], generations),
    },
  ]
  if (!props.model.creatures.some((c) => c.id === creature.parentId)) {
    const { total } = creature.spawn
    found.push({
      key: "total",
      label: t("graph.team.livingBelow", { n: descendantsOf(props.model, creature.id).length }),
      value: asOption(total),
      options: options([5, 10, 20, 50, 100], total),
    })
  }
  return found
})

async function change(key, value) {
  busy.value = true
  try {
    await props.actions.setSpawnBudget(props.creature, { [key]: value === UNLIMITED ? value : Number(value) })
  } finally {
    busy.value = false
    // Shows the server's value again when the change was refused.
    nonce.value += 1
  }
}
</script>
