<template>
  <div class="flex flex-col gap-5">
    <form class="flex flex-col gap-2" @submit.prevent="find(address)">
      <label :class="LABEL" for="kt-host-address">{{ t("hosts.add.address") }}</label>
      <div class="flex items-stretch gap-2">
        <input id="kt-host-address" ref="first" v-model="address" type="text" inputmode="url" autocomplete="off" autocapitalize="none" spellcheck="false" :class="[INPUT, 'flex-1', problem ? 'border-coral!' : '']" placeholder="192.168.1.20:8001" data-test="host-address" @input="reset" />
        <button v-if="canScan" type="button" :class="[SECONDARY, 'px-3!']" :title="t('hosts.scan')" :aria-label="t('hosts.scan')" data-test="host-scan" @click="scan"><span class="i-carbon-qr-code kt-text-title" /></button>
        <button v-if="!found" type="submit" :class="PRIMARY" :disabled="busy || !address.trim()" data-test="host-connect"><span v-if="busy" class="i-carbon-circle-dash animate-spin" />{{ t("hosts.add.connect") }}</button>
      </div>
      <QrCamera v-if="scanning" @found="scanned" @cancel="scanning = false" @failed="cameraFailed" />
      <p v-if="problem" :class="ERROR" role="alert" data-test="host-problem">{{ problem }}</p>
      <p v-else-if="!found" :class="HINT">{{ t("hosts.add.hint") }}</p>
    </form>

    <template v-if="found">
      <p class="m-0 flex items-center gap-2 kt-text-caption text-warm-600 dark:text-warm-300" data-test="host-found"><span class="i-carbon-checkmark-filled shrink-0 text-aquamarine" />{{ t("hosts.add.found", { address: shownAddress(found.url) }) }}</p>
      <PageCode v-if="found.status === 'page'" :key="found.url" :url="found.url" :code="code" @allowed="allowed" />
      <TokenField v-else-if="found.status === 'token'" :label="t('hosts.token.label')" :hint="t('hosts.token.where')" :command="TOKEN_COMMAND" :own-home="!!found.capabilities.own_home" :action="t('hosts.add.next')" :test="tryToken" test-id="host-token" />
      <section v-else-if="found.status === 'login'" class="flex flex-col gap-3">
        <h3 class="m-0 kt-text-body font-semibold text-warm-800 dark:text-warm-100">{{ t("hosts.add.login") }}</h3>
        <LoginPane :host="{ url: found.url, token, pageKey }" :registration="found.capabilities.multi_user.registration" :first-admin="found.firstAdmin" :contact="found.capabilities.contact" :own-home="!!found.capabilities.own_home" @success="loggedIn" />
      </section>
      <form v-else class="flex flex-col gap-2" @submit.prevent="save">
        <label>
          <span :class="LABEL">{{ t("hosts.name") }}</span>
          <input ref="nameInput" v-model="name" type="text" autocomplete="off" :class="INPUT" :placeholder="shownAddress(found.url)" data-test="host-name" />
        </label>
        <div class="flex justify-end pt-1">
          <button type="submit" :class="PRIMARY" data-test="host-save">{{ t("hosts.add.save") }}</button>
        </div>
      </form>
    </template>
  </div>
</template>

<script setup>
import { nextTick, onMounted, ref } from "vue"

import LoginPane from "@/features/accounts/auth/LoginPane.vue"
import QrCamera from "@/features/accounts/hosts/add/QrCamera.vue"
import { canScan, scanWithApp } from "@/features/accounts/hosts/add/scan"
import { ERROR, HINT, INPUT, LABEL, PRIMARY, SECONDARY, TOKEN_COMMAND } from "@/features/accounts/hosts/fields/styles"
import PageCode from "@/features/accounts/hosts/fields/PageCode.vue"
import TokenField from "@/features/accounts/hosts/fields/TokenField.vue"
import { useHostWords } from "@/features/accounts/hosts/hostWords"
import { useHostsStore } from "@/platform/hosts/hosts"
import { pageOrigin, parseHostInput, shownAddress } from "@/platform/hosts/address"
import { findHost, probeHost } from "@/platform/hosts/probe"
import { useI18n } from "@/platform/i18n/i18n"

/** Add a server from its address or its link. It asks only for what the server wants, and saves it once it answered. */
const props = defineProps({
  link: { type: String, default: "" },
})
const emit = defineEmits(["saved"])

const { t } = useI18n()
const { hostProblem } = useHostWords()
const hosts = useHostsStore()

const first = ref(null)
const nameInput = ref(null)
const address = ref("")
const found = ref(null)
const problem = ref("")
const busy = ref(false)
const scanning = ref(false)
const name = ref("")
const code = ref("")
let token = ""
let pageKey = ""
let session = null
let attempt = 0

onMounted(() => (props.link ? find(props.link) : first.value?.focus()))

function reset() {
  attempt += 1
  busy.value = false
  found.value = null
  problem.value = ""
  token = pageKey = code.value = ""
  session = null
}

async function find(text) {
  reset()
  const wanted = parseHostInput(text)
  if (!wanted) return (problem.value = t("hosts.problem.notAddress"))
  // The link's token stays out of the field.
  address.value = shownAddress(wanted.urls[0])
  if (wanted.urls.includes(pageOrigin())) return (problem.value = t("hosts.problem.same"))
  const mine = attempt
  busy.value = true
  const answer = await findHost(wanted.urls, { token: wanted.token })
  if (mine !== attempt) return
  busy.value = false
  token = wanted.token
  code.value = wanted.code || ""
  const known = hosts.hosts.find((h) => h.url === answer.url)?.pageKey
  if (answer.status === "page" && known) return allowed(known, answer.url)
  take(answer)
}

/** Go on with an answer of the server; whatever it still wants is asked next. */
function take(answer) {
  if (!["ok", "page", "token", "login"].includes(answer.status)) return (problem.value = hostProblem(answer))
  if (answer.status === "token" && answer.wrong) problem.value = t("hosts.problem.linkToken")
  found.value = answer
  if (answer.status !== "ok") return
  const saved = hosts.hosts.find((h) => h.url === answer.url)
  name.value = saved?.name || answer.name || ""
  nextTick(() => nameInput.value?.select())
}

async function tryToken(text) {
  const answer = await probeHost({ url: found.value.url, token: text, pageKey })
  if (answer.status === "token" || hostProblem(answer)) return hostProblem(answer)
  token = text
  problem.value = ""
  take({ ...answer, url: found.value.url })
}

/** Go on with the key of a page that was allowed; one the server forgot leads to the question again. */
async function allowed(key, url = found.value.url) {
  const mine = attempt
  const answer = await probeHost({ url, token, pageKey: key })
  if (mine !== attempt) return
  pageKey = answer.status === "page" ? "" : key
  take({ ...answer, url })
}

async function loggedIn(answer) {
  session = answer
  take({ ...(await probeHost({ url: found.value.url, token, pageKey, userToken: answer.token })), url: found.value.url })
}

function save() {
  const id = hosts.addHost({ name: name.value, url: found.value.url, token, pageKey })
  if (session?.token) hosts.setUserSession(id, { userToken: session.token, user: session.user })
  emit("saved", id)
}

async function scan() {
  if (!scanWithApp) return (scanning.value = !scanning.value)
  const text = await scanWithApp().catch(() => "")
  if (text) scanned(text)
}
function scanned(text) {
  scanning.value = false
  find(text)
}
function cameraFailed() {
  scanning.value = false
  problem.value = t("hosts.problem.camera")
}
</script>
