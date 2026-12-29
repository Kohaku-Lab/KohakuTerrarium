<template>
  <div v-if="host" class="flex flex-col gap-6" data-test="host-edit-page">
    <header class="flex flex-col gap-1">
      <p class="m-0 flex items-center gap-2 kt-text-body text-warm-700 dark:text-warm-200"><span class="w-2 h-2 rounded-full shrink-0" :class="status.dot" />{{ status.text }}</p>
      <p class="m-0 kt-text-caption text-warm-500 break-all">
        {{ shownAddress(host.url) }}<template v-if="answer?.version"> · KohakuTerrarium {{ answer.version }}</template>
      </p>
    </header>

    <form v-if="id !== null" class="flex flex-col" @submit.prevent="rename">
      <label :class="LABEL" for="kt-host-name">{{ t("hosts.name") }}</label>
      <div class="flex gap-2">
        <input id="kt-host-name" v-model="name" type="text" autocomplete="off" :class="[INPUT, 'flex-1']" :placeholder="shownAddress(host.url)" data-test="host-name" />
        <button v-if="name.trim() !== host.name" type="submit" :class="PRIMARY" data-test="host-rename">{{ t("common.save") }}</button>
      </div>
    </form>

    <PageCode v-if="answer?.status === 'page' && id !== null" :url="host.url" @allowed="allowed" />

    <SavedToken v-if="host.token || answer?.status === 'token'" :label="t('hosts.token.label')" :hint="t('hosts.token.where')" :command="TOKEN_COMMAND" :own-home="!!caps?.own_home" :saved="!!host.token" :wrong="answer?.status === 'token'" :test="saveToken" test-id="host-token" @forget="forget('token')" />

    <section v-if="caps?.multi_user?.enabled" class="flex flex-col gap-2" data-test="host-account">
      <h3 :class="[LABEL, 'm-0! mb-1.5!']">{{ t("hosts.account") }}</h3>
      <LoginPane v-if="loggingIn" cancellable :host="host" :registration="caps.multi_user.registration" :contact="caps.contact" @success="loggedIn" @cancel="loggingIn = false" />
      <div v-else class="flex items-center gap-2">
        <span class="flex-1 min-w-0 truncate kt-text-body" :class="answer?.user ? 'text-warm-800 dark:text-warm-100' : 'text-warm-500'">{{ answer?.user?.username || t("hosts.nobody") }}</span>
        <button v-if="answer?.user" type="button" :class="SECONDARY" data-test="host-logout" @click="logOut">{{ t("auth.user.logout") }}</button>
        <button v-else type="button" :class="SECONDARY" data-test="host-login" @click="loggingIn = true">{{ t("hosts.login.submit") }}</button>
      </div>
    </section>

    <SavedToken v-if="host.adminToken || caps?.admin_token?.enabled" :label="t('hosts.admin.label')" :hint="t('hosts.admin.hint')" :saved="!!host.adminToken" :wrong="answer?.adminToken === 'wrong'" :test="saveAdminToken" test-id="host-admin-token" @forget="forget('adminToken')" />

    <div v-if="id !== null" class="kt-v2-line border-t pt-4 flex flex-wrap items-center gap-2">
      <template v-if="removing">
        <p class="m-0 flex-1 min-w-40 kt-text-caption text-warm-600 dark:text-warm-300">{{ t("hosts.remove.ask") }}</p>
        <button type="button" :class="SECONDARY" @click="removing = false">{{ t("common.cancel") }}</button>
        <button type="button" :class="[SECONDARY, DANGER]" data-test="host-remove-yes" @click="remove">{{ t("hosts.remove.yes") }}</button>
      </template>
      <button v-else type="button" :class="[SECONDARY, DANGER]" data-test="host-remove" @click="removing = true">{{ t("hosts.remove") }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import LoginPane from "@/features/accounts/auth/LoginPane.vue"
import SavedToken from "@/features/accounts/hosts/edit/SavedToken.vue"
import PageCode from "@/features/accounts/hosts/fields/PageCode.vue"
import { INPUT, LABEL, PRIMARY, SECONDARY, TOKEN_COMMAND } from "@/features/accounts/hosts/fields/styles"
import { useHostWords } from "@/features/accounts/hosts/hostWords"
import { callComputer, removeComputer } from "@/features/accounts/hosts/places/useAppPlace"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { shownAddress } from "@/platform/hosts/address"
import { forgetPage } from "@/platform/hosts/pairPage"
import { probeHost } from "@/platform/hosts/probe"
import { useI18n } from "@/platform/i18n/i18n"
import { reloadAnyway } from "@/platform/pageVersion/unsavedWork"

/** One server: its name, the logins it takes, and removing it. `id` is null for the page's own. */
const props = defineProps({
  id: { type: String, default: null },
  answer: { type: Object, default: null },
})
const emit = defineEmits(["changed", "removed"])

const DANGER = "text-coral-shadow! dark:text-coral-light! hover:border-coral/60!"

const { t } = useI18n()
const { hostStatus, hostProblem } = useHostWords()
const auth = useAuthStore()
const hosts = useHostsStore()

const host = computed(() => (props.id === null ? hosts.pageHost : hosts.hosts.find((h) => h.id === props.id)))
const caps = computed(() => props.answer?.capabilities)
const status = computed(() => hostStatus(props.answer))
const name = ref(host.value?.name || "")
const loggingIn = ref(false)
const removing = ref(false)

const askWith = (login) => probeHost({ ...host.value, url: props.id === null ? "" : host.value.url, ...login })

function rename() {
  callComputer(host.value, name.value.trim() || host.value.url)
  name.value = host.value.name
}

function allowed(pageKey) {
  hosts.updateHost(props.id, { pageKey })
  emit("changed")
}
async function saveToken(token) {
  const problem = hostProblem(await askWith({ token }))
  if (problem) return problem
  hosts.updateHost(props.id, { token })
  emit("changed")
}
async function saveAdminToken(adminToken) {
  const answer = await askWith({ adminToken })
  if (answer.adminToken === "wrong") return t("hosts.token.wrong")
  if (!["ok", "login"].includes(answer.status)) return hostProblem(answer) || t("hosts.status.token")
  hosts.updateHost(props.id, { adminToken })
  emit("changed")
}
function forget(field) {
  hosts.updateHost(props.id, { [field]: "" })
  emit("changed")
}

function loggedIn() {
  loggingIn.value = false
  emit("changed")
}
async function logOut() {
  const here = props.id === hosts.activeHostId
  await auth.logout(host.value)
  if (here) reloadAnyway()
  else emit("changed")
}
function remove() {
  forgetPage(host.value)
  removeComputer(host.value)
  emit("removed")
}
</script>
