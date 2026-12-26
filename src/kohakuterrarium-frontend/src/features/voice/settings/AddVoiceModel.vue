<template>
  <button v-if="!open" type="button" class="w-full min-h-9 max-md:min-h-11 px-2 flex items-center gap-2 rounded-md text-left kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800" data-test="voice-add" @click="open = true"><span class="i-carbon-add text-warm-500" aria-hidden="true" />{{ t("voiceModel.add") }}</button>
  <form v-else class="px-2 py-1.5 flex flex-col gap-2.5" data-test="voice-add-form" @submit.prevent="submit">
    <p class="m-0 kt-text-caption text-warm-600 dark:text-warm-400">{{ t("voiceModel.addHint") }}</p>
    <div class="flex flex-wrap gap-2">
      <el-select v-model="provider" size="small" class="!w-44 max-md:!w-full" :aria-label="t('switcher.provider')"><el-option v-for="one in providers" :key="one.name" :value="one.name" :label="one.title" /></el-select>
      <el-input v-model="model" size="small" class="!flex-1 !min-w-44" :placeholder="t('voiceModel.id')" :aria-label="t('voiceModel.id')" autocomplete="off" spellcheck="false" data-test="voice-add-id" />
    </div>
    <div class="flex justify-end gap-2">
      <KButton size="sm" variant="ghost" @click="open = false">{{ t("common.cancel") }}</KButton>
      <KButton size="sm" variant="primary" type="submit" :disabled="busy || !provider || !model.trim()" data-test="voice-add-save">{{ t("voiceModel.addIt") }}</KButton>
    </div>
  </form>
</template>

<script setup>
import { ref } from "vue"
import { ElInput, ElOption, ElSelect } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** A model for speech KT does not know: its provider and its id. */
const props = defineProps({
  providers: { type: Array, required: true },
  busy: { type: Boolean, default: false },
  add: { type: Function, required: true },
})
const { t } = useI18n()
const open = ref(false)
const provider = ref(props.providers.find((one) => one.available)?.name || "")
const model = ref("")

async function submit() {
  if (!(await props.add({ provider: provider.value, model: model.value.trim() }))) return
  model.value = ""
  open.value = false
}
</script>
