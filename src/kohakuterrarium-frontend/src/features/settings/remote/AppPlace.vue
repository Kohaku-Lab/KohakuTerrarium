<template>
  <SettingsGroup data-place="app-place">
    <SettingsRow :title="t('appPlace.list')" :hint="t('appPlace.setting.hint')" :status="whereRuns()">
      <KButton size="sm" data-control="place.choose" data-action="place" @click="choose">{{ t("appPlace.change") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useHostWords } from "@/features/accounts/hosts/hostWords"
import { useI18n } from "@/platform/i18n/i18n"

/** In the app of a phone: whether its KT runs on the phone or on a computer. */
const { t } = useI18n()
const { whereRuns } = useHostWords()
const choose = () => window.dispatchEvent(new Event("kt-open-host-picker"))
</script>
