<template>
  <section class="kt-v2-card p-4 flex flex-col gap-3" data-test="logins">
    <div class="flex items-center justify-between gap-2">
      <h4 class="kt-text-body font-medium text-warm-700 dark:text-warm-200">{{ t("accountLogins.title") }}</h4>
      <el-button size="small" plain @click="load">
        <span class="i-carbon-renew mr-1" />
        {{ t("common.refresh") }}
      </el-button>
    </div>
    <p class="kt-text-caption text-warm-400">{{ t("accountLogins.hint") }}</p>
    <p v-if="error" class="kt-text-caption text-coral" role="alert">{{ error }}</p>
    <ul class="flex flex-col gap-1">
      <li v-for="login in shown" :key="login.id" class="flex items-center gap-2 px-2 py-1.5 rounded hover:bg-warm-200/60 dark:hover:bg-warm-800" :data-login="login.kind">
        <span :class="ICONS[login.kind]" class="text-warm-400 shrink-0" aria-hidden="true" />
        <span class="flex-1 min-w-0">
          <span class="block break-words text-warm-700 dark:text-warm-300 kt-text-body">{{ nameOf(login) }}</span>
          <span class="block kt-text-caption text-warm-400">{{ login.this ? t("accountLogins.here") : t("accountLogins.used", { time: timeOf(login) }) }}</span>
        </span>
        <el-button v-if="!login.this" size="small" text type="danger" :aria-label="t('accountLogins.endNamed', { name: nameOf(login) })" :disabled="ending === login.id" data-test="login-end" @click="end(login)">{{ t("accountLogins.end") }}</el-button>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElButton, ElMessage } from "element-plus"

import { refusalText } from "@/features/accounts/refusal"
import { authApi } from "@/features/accounts/store/authApi"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import { relativeTime } from "@/platform/time/relativeTime"
import "@/platform/i18n/accountsTexts"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** The browsers and programs the account is logged in with; its API tokens have a card of their own. */
const ICONS = { browser: "i-carbon-devices", program: "i-carbon-application" }

const { t } = useI18n()
const locale = useLocaleStore()
const logins = ref([])
const error = ref("")
const ending = ref("")
const shown = computed(() => logins.value.filter(({ kind }) => kind in ICONS))

function nameOf({ kind, name }) {
  const device = name || t("accountLogins.unknown")
  return kind === "program" ? t("accountLogins.program", { name: device }) : device
}

const timeOf = (login) => relativeTime(login.last_used_at || login.created_at, locale.locale)

async function load() {
  error.value = ""
  try {
    logins.value = await authApi.listLogins()
  } catch (err) {
    error.value = refusalText(err, t)
  }
}

async function end(login) {
  ending.value = login.id
  try {
    await authApi.endLogin(login.id)
    ElMessage.success(t("accountLogins.ended"))
  } catch (err) {
    ElMessage.error(refusalText(err, t))
  } finally {
    ending.value = ""
    await load()
  }
}

defineExpose({ load })
load()
useServerChanged(["accounts"], load)
</script>
