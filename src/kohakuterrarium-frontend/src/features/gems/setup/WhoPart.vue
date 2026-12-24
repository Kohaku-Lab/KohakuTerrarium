<template>
  <div class="flex flex-col gap-4">
    <label class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.name") }}</span>
      <el-input v-model="draft.name" maxlength="40" data-test="gem-name" />
    </label>
    <LookChoice v-model="draft.look" :name="draft.name" />
    <div class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.creature") }}</span>
      <el-select v-model="draft.creature" filterable :empty-values="[null, undefined]" :aria-label="t('gems.setup.creature')" data-test="gem-creature">
        <el-option value="" :label="t('gems.setup.ownCreature')" />
        <el-option v-for="one in creatures" :key="one.path" :value="one.path" :label="one.name" />
      </el-select>
      <span :class="HINT">{{ t("gems.setup.creatureHint") }}</span>
    </div>
    <div class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.model") }}</span>
      <el-select v-model="draft.model" filterable :empty-values="[null, undefined]" :aria-label="t('gems.setup.model')" data-test="gem-model">
        <el-option value="" :label="standard ? t('gems.setup.standardModel', { name: nameOfModel(standard) }) : t('gems.setup.noModel')" />
        <el-option v-for="name in models" :key="name" :value="name" :label="name" />
      </el-select>
      <span v-if="!standard && !draft.model && !draft.creature" :class="HINT" data-test="gem-no-model"
        >{{ t("gems.setup.noModelHint") }} <button v-if="auth.mayChangeHost" type="button" :class="LINK" data-test="gem-connect" @click="connectModel({ from: { kind: 'gem', id: 'gem' } })">{{ t("gems.setup.connect") }}</button></span
      >
    </div>
    <div class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.length") }}</span>
      <el-select v-model="draft.settings.compact_at" :aria-label="t('gems.setup.length')" data-test="gem-length">
        <el-option v-for="size in sizes" :key="size" :value="size" :label="size ? t('gems.setup.lengthTokens', { n: size / 1000 }) : t('gems.setup.lengthWhole')" />
      </el-select>
      <span :class="HINT">{{ t("gems.setup.lengthHint") }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import LookChoice from "@/features/gems/setup/LookChoice.vue"
import { HINT, LABEL, LINK } from "@/features/gems/setup/words"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { connectModel } from "@/features/setup/state"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** Who the Gem is: its name, the creature it is made from and its model. */
defineProps({
  creatures: { type: Array, required: true },
  models: { type: Array, required: true },
  standard: { type: String, default: "" },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()
const auth = useAuthStore()
const nameOfModel = useModelNames()

const SIZES = [200_000, 400_000, 600_000]
// One set elsewhere stays in the list; 0 is as much as the model holds.
const sizes = computed(() => {
  const all = new Set([...SIZES, draft.value.settings.compact_at])
  return [...[...all].filter(Boolean).sort((a, b) => a - b), 0]
})
</script>
