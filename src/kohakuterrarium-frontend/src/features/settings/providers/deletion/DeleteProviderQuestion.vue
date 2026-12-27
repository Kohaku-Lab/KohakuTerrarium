<template>
  <div class="flex flex-col gap-2" data-test="delete-provider-question">
    <p class="m-0 break-words">{{ t("deleteProvider.question", { name: title || name }) }}</p>
    <div v-if="presets.length" class="flex flex-col gap-0.5" data-test="delete-presets">
      <label class="inline-flex items-start gap-2 py-2 cursor-pointer select-none">
        <input type="checkbox" class="mt-1 shrink-0 w-3.5 h-3.5 rounded border-warm-300 dark:border-warm-600 accent-iolite cursor-pointer" @change="$emit('presets', $event.target.checked)" />
        <span>{{ t("deleteProvider.presets", { n: presets.length }) }}</span>
      </label>
      <ul class="m-0 pl-5.5 max-h-40 overflow-y-auto list-none font-mono kt-text-caption text-secondary" data-test="delete-preset-names">
        <li v-for="preset in presets" :key="preset" class="break-all">{{ preset }}</li>
      </ul>
      <p class="m-0 pl-5.5 kt-text-caption text-secondary">{{ t("deleteProvider.presetsStay") }}</p>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue"

import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** The question before a provider is deleted: its presets by name, and `presets` tells whether they go too. */
const props = defineProps({ name: { type: String, required: true }, title: { type: String, default: "" } })
defineEmits(["presets"])
const { t } = useI18n()
const presets = ref([])

onMounted(async () => {
  try {
    const { profiles } = await settingsAPI.getProfiles()
    presets.value = profiles.filter((p) => p.provider === props.name).map((p) => p.name)
  } catch {
    // Without the list only the provider is deleted.
  }
})
</script>
