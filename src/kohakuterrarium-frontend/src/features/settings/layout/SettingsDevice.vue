<template>
  <div class="px-4 pt-4 pb-1 kt-text-micro uppercase tracking-wider text-warm-400">{{ t("touch.settings.device") }}</div>
  <button type="button" :class="ROW" data-test="settings-host" @click="pickHost">
    <span class="i-carbon-bare-metal-server kt-text-title text-warm-500 shrink-0" />
    <span class="flex-1 min-w-0">
      <span class="block kt-text-emphasis text-warm-800 dark:text-warm-100">{{ t("touch.settings.host") }}</span>
      <span class="block truncate kt-text-caption text-warm-500">{{ host }}</span>
    </span>
    <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
  </button>
  <button v-if="auth.isAdmin" type="button" :class="ROW" data-test="settings-admin" @click="tabs.openTab({ kind: 'admin', id: 'admin', label: t('touch.settings.admin') })">
    <span class="i-carbon-user-admin kt-text-title text-warm-500 shrink-0" />
    <span class="flex-1 min-w-0 kt-text-emphasis text-warm-800 dark:text-warm-100">{{ t("touch.settings.admin") }}</span>
    <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
  </button>
  <div class="h-4" />
</template>

<script setup>
import { computed } from "vue"

import { useHostWords } from "@/features/accounts/hosts/hostWords"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/** The end of the phone's settings list: the host this device talks to, and the admin page for an admin. */
const ROW = "kt-v2-line border-x-0 border-t-0 w-full min-h-14 flex items-center gap-3 px-4 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800"

const { t } = useI18n()
const auth = useAuthStore()
const hosts = useHostsStore()
const tabs = useTabsStore()
const { hostName } = useHostWords()
const host = computed(() => hostName(hosts.loginHost))

const pickHost = () => window.dispatchEvent(new Event("kt-open-host-picker"))
</script>
