<template>
  <div class="kt-v2 kt-v2-chrome kt-v2-line kt-tap shrink-0 px-4 py-1.5 flex flex-wrap items-center gap-x-4 border-b kt-text-caption leading-5 text-warm-600 dark:text-warm-300" data-test="setup-demo-mark">
    <span class="flex-1 min-w-[12rem]"><span class="i-carbon-play-outline mr-1.5 align-[-2px] text-amber" aria-hidden="true" />{{ text || t("setup.demoMark") }}</span>
    <button type="button" :class="LINK" data-test="setup-demo-connect" @click="openSettingsSection('setup')">{{ t("setup.connect") }}</button>
  </div>
</template>

<script setup>
import { LINK } from "@/features/accounts/hosts/fields/styles"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { useI18n } from "@/platform/i18n/i18n"

/** Says for as long as the session is open that its answers are not from a model. */
defineProps({ text: { type: String, default: "" } })

const { t } = useI18n()
</script>
