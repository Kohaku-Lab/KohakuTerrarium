<template>
  <SettingsGroup v-if="space?.accounts.length" data-place="people-space" :title="t('settings.people.title')" data-test="people-space">
    <SettingsRow :title="t('settings.people.row')" :hint="t('settings.people.hint')" :status="t('settings.people.free', { size: formatBytes(space.free) })">
      <template #detail>
        <dl class="mt-2 grid grid-cols-[minmax(0,max-content)_auto] gap-x-4 gap-y-1 kt-text-caption">
          <template v-for="one in space.accounts" :key="one.id">
            <dt class="text-warm-500 break-words">{{ one.username || t("settings.people.gone", { folder: one.folder }) }}</dt>
            <dd class="text-warm-700 dark:text-warm-300 tabular-nums whitespace-nowrap">{{ formatBytes(one.bytes) }}</dd>
          </template>
        </dl>
      </template>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { onActivated, onMounted, ref } from "vue"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { authApi } from "@/features/accounts/store/authApi"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** For administrators: what KT keeps for each account, those that are deleted included. */
const { t } = useI18n()
const space = ref(null)

async function load() {
  try {
    space.value = await authApi.accountSpace()
  } catch {
    /* A server that does not tell it shows none. */
  }
}
onMounted(load)
onActivated(load)
</script>
