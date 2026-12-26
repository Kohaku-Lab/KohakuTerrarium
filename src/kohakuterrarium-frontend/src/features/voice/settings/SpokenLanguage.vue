<template>
  <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
    <div class="flex-1 basis-40 min-w-0">
      <div class="kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("voiceModel.language") }}</div>
      <div class="kt-text-caption text-warm-600 dark:text-warm-400">{{ t("voiceModel.languageHint") }}</div>
    </div>
    <el-select :model-value="spokenLanguage || USUAL" size="small" filterable class="!w-60 max-md:!w-full" :aria-label="t('voiceModel.language')" data-test="voice-language" @change="spokenLanguage = $event === USUAL ? '' : $event">
      <el-option :value="USUAL" :label="usual" />
      <el-option v-if="locale !== 'en'" value="any" :label="t('voiceModel.languageAny')" />
      <el-option v-for="[tag, name] in LANGUAGES" :key="tag" :value="tag" :label="name" />
    </el-select>
  </div>
</template>

<script setup>
import { computed } from "vue"
import { ElOption, ElSelect } from "element-plus"

import { spokenLanguage } from "@/features/voice/prefs"
import { useI18n } from "@/platform/i18n/i18n"
import { LOCALE_DISPLAY_NAMES } from "@/platform/i18n/locale"

/** Which language the user speaks; an English page says nothing of it, so there it is found out. */
const LANGUAGES = [...Object.entries(LOCALE_DISPLAY_NAMES), ["es", "Español"], ["fr", "Français"], ["it", "Italiano"], ["pt", "Português"], ["nl", "Nederlands"], ["pl", "Polski"], ["ru", "Русский"], ["tr", "Türkçe"], ["vi", "Tiếng Việt"], ["id", "Bahasa Indonesia"], ["th", "ไทย"], ["ar", "العربية"], ["hi", "हिन्दी"]]
/** What stands for no choice; the select shows an empty value as nothing. */
const USUAL = "usual"
const { t, locale } = useI18n()
const usual = computed(() => (locale.value === "en" ? t("voiceModel.languageAny") : t("voiceModel.languageUsual", { language: LOCALE_DISPLAY_NAMES[locale.value] })))
</script>
