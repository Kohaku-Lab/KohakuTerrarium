<template>
  <div class="flex flex-col gap-1.5">
    <span :class="LABEL">{{ t("gems.setup.model") }}</span>
    <el-select v-if="!known || standard || models.length" v-model="draft.model" filterable :empty-values="[null, undefined]" :aria-label="t('gems.setup.model')" data-test="gem-model">
      <el-option value="" :label="unset" />
      <el-option v-for="name in models" :key="name" :value="name" :label="name" />
    </el-select>
    <span v-if="known && !standard && !draft.model && !draft.creature" :class="HINT" data-test="gem-no-model"
      >{{ t("gems.setup.noModelHint") }} <button v-if="auth.mayChangeHost" type="button" :class="LINK" data-test="gem-connect" @click="connectModel({ from: { kind: 'gem', id: 'gem' } })">{{ t("gems.setup.connect") }}</button></span
    >
  </div>
</template>

<script setup>
import { computed } from "vue"

import { HINT, LABEL, LINK } from "@/design/settings/formText"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { connectModel } from "@/state/setup/state"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** The model of the Gem, and the way to get one where KT has none. */
const props = defineProps({
  models: { type: Array, required: true },
  standard: { type: String, default: "" },
  // Whether KT has told its standard model, or that it has none.
  known: { type: Boolean, default: true },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()
const auth = useAuthStore()
const nameOfModel = useModelNames()
/** What stands there for a Gem without a model of its own. */
const unset = computed(() => {
  if (!props.known) return t("common.loading")
  return props.standard ? t("gems.setup.standardModel", { name: nameOfModel(props.standard) }) : t("gems.setup.noModel")
})
</script>
