<template>
  <div v-if="gate" class="px-4 py-3" data-test="gate-options">
    <button type="button" class="w-full flex items-center gap-2 text-left kt-text-body text-warm-700 dark:text-warm-200" :aria-expanded="open" @click="open = !open">
      <span class="flex-1 min-w-0">{{ t("behaviour.ask.more") }}</span>
      <span class="shrink-0 text-warm-500" :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" />
    </button>
    <ModuleEditForm v-if="open" class="mt-3" :name="gate.name" :schema="gate.schema" :values="gate.options" :presentation="presentation" :submit-fn="save" @applied="gate = { ...gate, options: $event.options }" />
  </div>
</template>

<script setup>
import { ref } from "vue"

import ModuleEditForm from "@/features/settings/modules/ModuleEditForm.vue"
import { modulePresentation } from "@/features/settings/modules/modulePresentation"
import { moduleDefaultsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** What new sessions ask about, how long a question waits and where it appears. */
const { t, locale } = useI18n()
const open = ref(false)
const gate = ref(null)
const presentation = (values) => modulePresentation(gate.value, values, t, locale.value)
const save = (name, values) => moduleDefaultsAPI.patch("plugin", name, { values })

moduleDefaultsAPI
  .list()
  .then((modules) => (gate.value = modules.find((one) => one.type === "plugin" && one.name === "permgate") || null))
  .catch(() => {})
</script>
