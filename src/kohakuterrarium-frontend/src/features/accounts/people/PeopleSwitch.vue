<template>
  <SettingsGroup v-if="status" data-place="people" :title="t(status.on ? 'people.on.title' : 'people.title')" :description="t(status.on ? 'people.on.hint' : 'people.hint')" data-test="people-switch">
    <template v-if="status.on">
      <SettingsRow v-if="auth.isAdmin" :title="t('people.accounts')" :hint="t('people.accounts.hint')">
        <KButton size="sm" variant="primary" data-control="people.accounts" @click="openAccounts">{{ t("people.accounts.open") }}</KButton>
      </SettingsRow>
      <SettingsRow :title="t('people.machines')" :hint="t('people.machines.hint')">
        <KButton size="sm" @click="openSettingsSection('sites', { anchor: 'machines-join' })">{{ t("people.machines.open") }}</KButton>
      </SettingsRow>
      <SettingsRow v-if="!status.given" :title="t('people.off')" :hint="t('people.off.hint')">
        <KButton size="sm" :disabled="busy" data-control="people.off" @click="turnOff">{{ t(busy ? "people.changing" : "people.off.button") }}</KButton>
      </SettingsRow>
    </template>
    <form v-else-if="!status.given" class="px-4 py-3 flex flex-col gap-3" @submit.prevent="turnOn">
      <ul class="m-0 pl-4 flex flex-col gap-1 list-disc kt-text-caption text-warm-500">
        <li>{{ oldest ? t("people.before", { name: oldest }) : t("people.first") }}</li>
        <li>{{ t("people.pause") }}</li>
        <li>{{ t("people.next") }}</li>
      </ul>
      <div class="flex flex-col gap-3 max-w-sm">
        <label>
          <span :class="LABEL">{{ t("hosts.login.username") }}</span>
          <input v-model="form.username" type="text" autocomplete="username" autocapitalize="none" spellcheck="false" :class="INPUT" data-control="people.name" @input="error = ''" />
        </label>
        <label>
          <span :class="LABEL">{{ t("hosts.login.password") }}</span>
          <input v-model="form.password" :type="shown ? 'text' : 'password'" autocomplete="new-password" :class="INPUT" data-control="people.password" @input="error = ''" />
        </label>
        <label class="flex items-center gap-2 kt-text-caption text-warm-500 cursor-pointer"><input v-model="shown" type="checkbox" class="accent-iolite" />{{ t("people.show") }}</label>
      </div>
      <KButton type="submit" variant="primary" class="self-start max-md:self-stretch" :disabled="busy || !complete" data-control="people.on">{{ t(busy ? "people.changing" : "people.button") }}</KButton>
    </form>
    <p v-if="status.given" class="m-0 px-4 py-3 kt-text-caption text-warm-500" data-test="people-given">{{ t(status.on ? "people.given.on" : "people.given.off") }}</p>
    <p v-if="error" class="m-0 px-4 py-3 kt-text-body text-[var(--kg-ink-coral)]" role="alert" data-test="people-error">{{ error }}</p>
  </SettingsGroup>
</template>

<script setup>
import { computed, reactive, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { INPUT, LABEL } from "@/features/accounts/hosts/fields/styles"
import { refusalText } from "@/features/accounts/refusal"
import { authApi } from "@/features/accounts/store/authApi"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { useTabsStore } from "@/state/tabs/tabs"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { reloadPage } from "@/platform/pageVersion/reloadPage"
import "@/platform/i18n/accountsTexts"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Settings, Account: whether everybody who opens this KT logs in, for whoever runs it. */
const { t } = useI18n()
const auth = useAuthStore()
const tabs = useTabsStore()
/** What the server says; null where it cannot be asked, as an older one. */
const status = ref(null)
const form = reactive({ username: "", password: "" })
const shown = ref(false)
const busy = ref(false)
const error = ref("")
const complete = computed(() => form.username.trim().length > 1 && form.password.length > 0)
const oldest = computed(() => status.value.administrators[0] || "")

const look = () =>
  authApi.readAccounts().then(
    (found) => (status.value = found),
    () => {},
  )
look()
useServerChanged(["accounts"], look)

const openAccounts = () => tabs.openTab({ kind: "admin", id: "admin" })

async function change(turn) {
  busy.value = true
  error.value = ""
  try {
    await auth.changeAccounts(turn)
    // Everything this page has read is of somebody else now.
    reloadPage()
  } catch (failure) {
    error.value = refusalText(failure, t)
    busy.value = false
  }
}

const turnOn = () =>
  change((clientKind) =>
    authApi.turnAccountsOn({
      username: form.username.trim(),
      password: form.password,
      client_kind: clientKind,
    }),
  )
const turnOff = () => change(() => authApi.turnAccountsOff())
</script>
