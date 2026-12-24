<template>
  <div class="flex flex-col gap-1.5">
    <span :class="LABEL">{{ t("gems.setup.model") }}</span>
    <el-select v-if="standard || models.length" v-model="draft.model" filterable :empty-values="[null, undefined]" :aria-label="t('gems.setup.model')" data-test="gem-model">
      <el-option value="" :label="standard ? t('gems.setup.standardModel', { name: nameOfModel(standard) }) : t('gems.setup.noModel')" />
      <el-option v-for="name in models" :key="name" :value="name" :label="name" />
    </el-select>
    <span v-if="!standard && !draft.model && !draft.creature" :class="HINT" data-test="gem-no-model"
      >{{ t("gems.setup.noModelHint") }} <button v-if="auth.mayChangeHost" type="button" :class="LINK" data-test="gem-connect" @click="connectModel({ from: { kind: 'gem', id: 'gem' } })">{{ t("gems.setup.connect") }}</button></span
    >
  </div>
</template>

<script setup>
import { HINT, LABEL, LINK } from "@/features/gems/setup/words"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { connectModel } from "@/features/setup/state"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** The model of the Gem, and the way to get one where KT has none. */
defineProps({
  models: { type: Array, required: true },
  standard: { type: String, default: "" },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()
const auth = useAuthStore()
const nameOfModel = useModelNames()
</script>
