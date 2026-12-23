<template>
  <div class="kt-v2-card px-4 py-3 flex flex-wrap items-center justify-between gap-x-6 gap-y-2" data-place="compaction-model" data-test="compact-model">
    <div class="min-w-0 flex-1 basis-72">
      <div class="text-sm font-medium text-warm-800 dark:text-warm-100">{{ t("compactModel.title") }}</div>
      <p class="mt-0.5 kt-text-caption text-warm-500">{{ t("compactModel.hint") }}</p>
    </div>
    <ModelChoice :value="value" :options="options" :save="save" :label="t('compactModel.title')" :disabled="!ready" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import ModelChoice from "@/features/models/choice/ModelChoice.vue"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** Which model writes the summaries when the conversation of any creature is compacted. */
const props = defineProps({ backends: { type: Array, default: () => [] } })

const { t } = useI18n()
const value = ref("")
const ready = ref(false)
const options = computed(() => [{ value: "", label: t("compactModel.own") }])

async function load() {
  try {
    value.value = (await settingsAPI.getCompactModel()).compact_model || ""
    ready.value = true
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
}

async function save(model) {
  value.value = (await settingsAPI.setCompactModel(model)).compact_model
  ElMessage.success(t(value.value ? "compactModel.saved" : "compactModel.savedOwn", { model: value.value }))
  return value.value
}

onMounted(load)
// The setting goes with the presets of a deleted provider.
watch(() => props.backends, load)
</script>
