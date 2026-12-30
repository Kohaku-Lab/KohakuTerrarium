<template>
  <div>
    <button v-if="!open" type="button" class="min-h-9 max-md:min-h-11 px-2 flex items-center gap-2 rounded-md kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800" data-test="picture-add" @click="open = true"><span class="i-carbon-add" aria-hidden="true" />{{ t("pictureModel.add") }}</button>
    <form v-else class="px-2 flex flex-col gap-2.5" data-test="picture-add-form" @submit.prevent="submit">
      <p class="m-0 kt-text-caption text-warm-600 dark:text-warm-400">{{ t("pictureModel.addHint") }}</p>
      <div class="flex flex-wrap gap-2">
        <el-select v-model="provider" size="small" class="!w-44 max-md:!w-full" :aria-label="t('switcher.provider')" data-test="picture-add-provider">
          <el-option v-for="one in providers" :key="one.name" :value="one.name" :label="one.title" />
        </el-select>
        <el-input v-model="model" size="small" class="!flex-1 !min-w-44" :placeholder="t('pictureModel.id')" :aria-label="t('pictureModel.id')" autocomplete="off" spellcheck="false" data-test="picture-add-id" />
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <Segments v-model="format" :options="formats" :label="t('pictureModel.format')" test-id="picture-format" />
        <div class="ml-auto flex gap-2">
          <KButton size="sm" variant="ghost" @click="open = false">{{ t("common.cancel") }}</KButton>
          <KButton size="sm" variant="primary" type="submit" :disabled="busy || !provider || !model.trim()" data-test="picture-add-save">{{ t("pictureModel.addIt") }}</KButton>
        </div>
      </div>
      <p class="m-0 kt-text-caption text-warm-600 dark:text-warm-400">{{ t(`pictureModel.${format}Hint`) }}</p>
    </form>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElInput, ElOption, ElSelect } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import Segments from "@/design/choice/Segments.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** A picture model KT does not know: its provider, its id and how its service is asked. */
const props = defineProps({
  providers: { type: Array, required: true },
  busy: { type: Boolean, default: false },
  add: { type: Function, required: true },
})

const { t } = useI18n()
const open = ref(false)
const provider = ref(props.providers.find((one) => one.available)?.name || "")
const model = ref("")
const format = ref("openai")
const chosen = computed(() => props.providers.find((one) => one.name === provider.value))
// A KT before 3.0.2 names no formats.
const formats = computed(() => (chosen.value?.formats || ["openai", "gemini"]).map((id) => ({ id, label: t(`pictureModel.${id}`) })))
watch(chosen, (now) => (format.value = now?.format || "openai"), { immediate: true })

async function submit() {
  if (!(await props.add({ provider: provider.value, model: model.value.trim(), format: format.value }))) return
  model.value = ""
  open.value = false
}
</script>
