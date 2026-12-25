<template>
  <form class="flex flex-col gap-3" data-test="login-pane" @submit.prevent="submit">
    <p v-if="making" :class="HINT" data-test="login-first-admin">{{ t("hosts.login.firstAdmin") }}</p>
    <template v-else-if="missing === 'ask'">
      <p :class="HINT" data-test="login-no-admin">{{ t("hosts.login.noAdmin") }}</p>
      <CommandLine :command="ADMIN_COMMAND" :own-home="host ? ownHome : !!auth.capabilities.own_home" />
    </template>
    <label>
      <span :class="LABEL">{{ t("hosts.login.username") }}</span>
      <input ref="first" v-model="form.username" type="text" autocomplete="username" autocapitalize="none" spellcheck="false" :class="INPUT" data-test="login-username" @input="error = ''" />
    </label>
    <label>
      <span :class="LABEL">{{ t("hosts.login.password") }}</span>
      <input v-model="form.password" type="password" :autocomplete="registering ? 'new-password' : 'current-password'" :class="INPUT" data-test="login-password" @input="error = ''" />
    </label>
    <label v-if="registering && invited && !fromLink && !making">
      <span :class="LABEL">{{ t("hosts.login.invitation") }}</span>
      <input v-model="form.invitationToken" type="text" autocomplete="off" spellcheck="false" :class="INPUT" data-test="login-invitation" @input="error = ''" />
    </label>
    <p v-if="error" :class="ERROR" role="alert" data-test="login-error">{{ error }}</p>
    <p v-if="forgot" :class="HINT" data-test="login-forgot">{{ ask("hosts.login.forgot") }}</p>
    <p v-if="left" :class="HINT" role="status" data-test="login-wait">{{ t("hosts.login.wait", { seconds: left }) }}</p>
    <p v-else-if="!error && !mayRegister && !missing" :class="HINT" data-test="login-closed">{{ ask(fromLink ? "hosts.login.linkClosed" : "hosts.login.closed") }}</p>
    <div class="flex flex-wrap items-center justify-end gap-2 pt-1">
      <button v-if="mayRegister" type="button" :class="[LINK, 'mr-auto -ml-1']" data-test="login-toggle" @click="toggle">{{ t(registering ? "hosts.login.haveAccount" : "hosts.login.noAccount") }}</button>
      <button v-if="cancellable" type="button" :class="SECONDARY" @click="$emit('cancel')">{{ t("common.cancel") }}</button>
      <button type="submit" :class="PRIMARY" :disabled="busy || !complete || left > 0" data-test="login-submit"><span v-if="busy" class="i-carbon-circle-dash animate-spin" />{{ t(registering ? "hosts.login.register" : "hosts.login.submit") }}</button>
    </div>
  </form>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import { ADMIN_COMMAND, ERROR, HINT, INPUT, LABEL, LINK, PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import { refusalText } from "@/features/accounts/refusal"
import { useAuthStore } from "@/platform/hosts/auth"
import { withContact } from "@/platform/hosts/contact"
import { useI18n } from "@/platform/i18n/i18n"
import { useNow } from "@/platform/time/useNow"

/** User name and password for `host`, or for the active one; also makes an account where the server allows it. */
const props = defineProps({
  cancellable: { type: Boolean, default: false },
  host: { type: Object, default: null },
  /** How `host` takes new accounts: `open`, `invite_only` or `admin_only`. */
  registration: { type: String, default: "" },
  /** What `host` says while it has no administrator: `make` or `ask`. */
  firstAdmin: { type: String, default: "" },
  /** Whom to ask on `host`, in the words of its administrator. */
  contact: { type: String, default: "" },
  /** Whether `host` keeps its files in another folder than the usual one. */
  ownHome: { type: Boolean, default: false },
})
const emit = defineEmits(["success", "cancel"])
/** Whether it makes a new account instead of asking for one. */
const registering = defineModel("registering", { type: Boolean, default: false })

const auth = useAuthStore()
const { t } = useI18n()

const first = ref(null)
const ask = (key) => withContact(t(key), props.host ? props.contact : auth.contact)
const mode = computed(() => props.registration || auth.registrationMode)
const invited = computed(() => mode.value === "invite_only")
const missing = computed(() => (props.host ? props.firstAdmin : auth.firstAdmin))
const mayRegister = computed(() => missing.value === "make" || invited.value || mode.value === "open")
// The page's own server gave the link; another server knows nothing of it.
const fromLink = computed(() => !props.host && !!auth.invitation)
registering.value = missing.value === "make" || (fromLink.value && mayRegister.value)
const making = computed(() => registering.value && missing.value === "make")
const form = ref({ username: "", password: "", invitationToken: fromLink.value ? auth.invitation : "" })
const error = ref("")
const busy = ref(false)
/** Whether a password was wrong here, so that whoever forgot theirs reads what to do. */
const wrong = ref(false)
const forgot = computed(() => wrong.value && !registering.value)

const now = useNow(1000)
/** The name whose next try has to wait, for how many seconds, and when that is over. */
const wait = ref({ name: "", seconds: 0, until: 0 })
const left = computed(() => {
  const { name, seconds, until } = wait.value
  if (registering.value || nameOf(form.value.username) !== name) return 0
  return Math.max(0, Math.min(seconds, Math.ceil((until - now.value) / 1000)))
})

const complete = computed(() => {
  const { username, password, invitationToken } = form.value
  return username.trim() && password && (!registering.value || making.value || !invited.value || invitationToken.trim())
})

onMounted(() => first.value?.focus())

function toggle() {
  registering.value = !registering.value
  error.value = ""
}

function nameOf(username) {
  return username.trim().toLowerCase()
}

function holdBack(username, seconds) {
  wait.value = { name: nameOf(username), seconds, until: Date.now() + seconds * 1000 }
}

function problem(err) {
  const answer = err?.response
  if (!answer) return t("hosts.login.noAnswer")
  wrong.value ||= answer.status === 401 || answer.data?.detail?.error === "login_wait"
  if (answer.data?.detail?.error === "login_wait") return ""
  if (answer.status === 401) return t("hosts.login.wrong")
  return refusalText({ response: answer }, t, t("hosts.login.failed"))
}

function send(login, invitationToken) {
  if (making.value) return auth.makeFirstAdmin(login)
  return registering.value ? auth.register({ ...login, invitationToken }) : auth.login(login)
}

async function submit() {
  if (busy.value || !complete.value || left.value) return
  const { username, password, invitationToken } = form.value
  const login = { username: username.trim(), password, host: props.host }
  busy.value = true
  error.value = ""
  try {
    emit("success", await send(login, invitationToken.trim()))
  } catch (err) {
    error.value = problem(err)
    holdBack(username, err?.response?.data?.detail?.wait_seconds || 0)
    if (making.value && err?.response?.status === 404) {
      await auth.check()
      registering.value = false
    }
  } finally {
    busy.value = false
  }
}
</script>
