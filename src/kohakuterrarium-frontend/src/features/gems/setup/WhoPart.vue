<template>
  <div class="flex flex-col gap-4">
    <label class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.name") }}</span>
      <el-input v-model="draft.name" maxlength="40" data-test="gem-name" />
    </label>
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
        <el-option value="" :label="standard ? t('gems.setup.standardModel', { name: standard }) : t('gems.setup.noModel')" />
        <el-option v-for="name in models" :key="name" :value="name" :label="name" />
      </el-select>
      <span v-if="!standard && !draft.model && !draft.creature" :class="HINT" data-test="gem-no-model"
        >{{ t("gems.setup.noModelHint") }} <a :href="CONNECT" :class="LINK">{{ t("gems.setup.connect") }}</a></span
      >
    </div>
  </div>
</template>

<script setup>
import { CONNECT, HINT, LABEL, LINK } from "@/features/gems/setup/words"
import { useI18n } from "@/platform/i18n/i18n"

/** Who the Gem is: its name, the creature it is made from and its model. */
defineProps({
  creatures: { type: Array, required: true },
  models: { type: Array, required: true },
  standard: { type: String, default: "" },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()
</script>
