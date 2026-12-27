<template>
  <div data-place="own-providers">
    <button type="button" :class="ROW" :aria-expanded="form.shown" data-control="provider.add" data-test="provider-own" @click="form.shown ? form.close() : form.open()">
      <span class="i-carbon-settings-adjust mt-0.5 shrink-0 kt-text-title text-iolite" aria-hidden="true" />
      <span class="flex-1 min-w-0">
        <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("settings.providers.addCustom") }}</span>
        <span class="block kt-text-caption leading-5 text-warm-500">{{ t("providers.own.hint") }}</span>
      </span>
      <span class="mt-1 shrink-0 text-warm-400" :class="form.shown ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" />
    </button>
    <OwnForm v-if="form.shown" :form="form" class="px-4 pt-1 pb-4" @saved="$emit('saved', $event)" />
  </div>
</template>

<script setup>
import OwnForm from "@/features/settings/providers/adding/OwnForm.vue"
import { ROW } from "@/features/settings/providers/adding/row"
import { useI18n } from "@/platform/i18n/i18n"

/** A row that unfolds the form of a provider of one's own, `form` of `useOwnProvider`. Emits `saved` with its name. */
defineProps({ form: { type: Object, required: true } })
defineEmits(["saved"])

const { t } = useI18n()
</script>
