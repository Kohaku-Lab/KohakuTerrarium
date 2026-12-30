<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.creature") }}</span>
      <el-select v-model="draft.creature" filterable :empty-values="[null, undefined]" :aria-label="t('gems.setup.creature')" data-test="gem-creature">
        <el-option value="" :label="t('gems.setup.ownCreature')" />
        <el-option v-for="one in offered" :key="one.path" :value="one.path" :label="one.name" />
      </el-select>
      <span :class="HINT">{{ t("gems.setup.creatureHint") }}</span>
    </div>
    <div class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.length") }}</span>
      <el-select :model-value="draft.settings.compact_at" :aria-label="t('gems.setup.length')" data-test="gem-length" @update:model-value="keepTo">
        <el-option v-for="size in sizes" :key="size" :value="size" :label="size ? t('gems.setup.lengthTokens', { n: formatTokens(size) }) : t('gems.setup.lengthWhole')" />
      </el-select>
      <span v-if="held && held !== draft.settings.compact_at" :class="HINT" data-test="gem-length-held">{{ t("gems.setup.lengthHeld", { size: formatTokens(held) }) }}</span>
      <span :class="HINT">{{ t("gems.setup.lengthHint") }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { nameOf } from "@/features/gems/model/diary"
import { withoutContext } from "@/features/models/inventory/contextLength"
import { HINT, LABEL } from "@/design/settings/formText"
import { formatTokens } from "@/platform/cost/usage"
import { useI18n } from "@/platform/i18n/i18n"

/** What the Gem is made from, and how much of its conversation it keeps. */
const props = defineProps({
  creatures: { type: Array, required: true },
  // How long its conversation gets with the model it has now, where that is known.
  held: { type: Number, default: 0 },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()

// The one it has stays in the list, also before the others are there.
const offered = computed(() => {
  const path = draft.value.creature
  if (!path || props.creatures.some((one) => one.path === path)) return props.creatures
  return [...props.creatures, { path, name: nameOf(path) }]
})

/** The length that is chosen last counts, so the model names none any more. */
function keepTo(size) {
  draft.value.settings.compact_at = size
  draft.value.model = withoutContext(draft.value.model)
}

const SIZES = [200_000, 400_000, 600_000]
// One set elsewhere stays in the list; 0 is as much as the model holds.
const sizes = computed(() => {
  const all = new Set([...SIZES, draft.value.settings.compact_at])
  return [...[...all].filter(Boolean).sort((a, b) => a - b), 0]
})
</script>
