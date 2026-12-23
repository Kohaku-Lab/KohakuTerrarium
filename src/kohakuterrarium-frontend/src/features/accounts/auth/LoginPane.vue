<template>
  <form class="flex flex-col gap-3" data-test="login-pane" @submit.prevent="submit">
    <label>
      <span :class="LABEL">{{ t("hosts.login.username") }}</span>
      <input ref="first" v-model="form.username" type="text" autocomplete="username" autocapitalize="none" spellcheck="false" :class="INPUT" data-test="login-username" @input="error = ''" />
    </label>
    <label>
      <span :class="LABEL">{{ t("hosts.login.password") }}</span>
      <input v-model="form.password" type="password" :autocomplete="registering ? 'new-password' : 'current-password'" :class="INPUT" data-test="login-password" @input="error = ''" />
    </label>
    <label v-if="registering && invited && !fromLink">
      <span :class="LABEL">{{ t("hosts.login.invitation") }}</span>
      <input v-model="form.invitationToken" type="text" autocomplete="off" spellcheck="false" :class="INPUT" data-test="login-invitation" @input="error = ''" />
    </label>
    <p v-if="error" :class="ERROR" role="alert" data-test="login-error">{{ error }}</p>
    <p v-else-if="!mayRegister" :class="HINT">{{ t("hosts.login.closed") }}</p>
    <div class="flex flex-wrap items-center justify-end gap-2 pt-1">
      <button v-if="mayRegister" type="button" :class="[LINK, 'mr-auto -ml-1']" data-test="login-toggle" @click="toggle">{{ t(registering ? "hosts.login.haveAccount" : "hosts.login.noAccount") }}</button>
      <button v-if="cancellable" type="button" :class="SECONDARY" @click="$emit('cancel')">{{ t("common.cancel") }}</button>
      <button type="submit" :class="PRIMARY" :disabled="busy || !complete" data-test="login-submit"><span v-if="busy" class="i-carbon-circle-dash animate-spin" />{{ t(registering ? "hosts.login.register" : "hosts.login.submit") }}</button>
    </div>
  </form>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { ERROR, HINT, INPUT, LABEL, LINK, PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** User name and password for `host`, or for the active one; also makes an account where the server allows it. */
const props = defineProps({
  cancellable: { type: Boolean, default: false },
  host: { type: Object, default: null },
  /** How `host` takes new accounts: `open`, `invite_only` or `admin_only`. */
  registration: { type: String, default: "" },
})
const emit = defineEmits(["success", "cancel"])
/** Whether it makes a new account instead of asking for one. */
const registering = defineModel("registering", { type: Boolean, default: false })

const auth = useAuthStore()
const { t } = useI18n()

const first = ref(null)
const mode = computed(() => props.registration || auth.registrationMode)
const invited = computed(() => mode.value === "invite_only")
const mayRegister = computed(() => invited.value || mode.value === "open")
// The page's own server gave the link; another server knows nothing of it.
const fromLink = computed(() => !props.host && !!auth.invitation)
registering.value = fromLink.value && mayRegister.value
const form = ref({ username: "", password: "", invitationToken: fromLink.value ? auth.invitation : "" })
const error = ref("")
const busy = ref(false)

const complete = computed(() => {
  const { username, password, invitationToken } = form.value
  return username.trim() && password && (!registering.value || !invited.value || invitationToken.trim())
})

onMounted(() => first.value?.focus())

function toggle() {
  registering.value = !registering.value
  error.value = ""
}

function problem(err) {
  const answer = err?.response
  if (!answer) return t("hosts.login.noAnswer")
  if (answer.status === 401) return t("hosts.login.wrong")
  const detail = answer.data?.detail
  return (typeof detail === "string" ? detail : detail?.message || detail?.error) || t("hosts.login.failed")
}

async function submit() {
  if (busy.value || !complete.value) return
  const { username, password, invitationToken } = form.value
  const login = { username: username.trim(), password, host: props.host }
  busy.value = true
  error.value = ""
  try {
    const answer = registering.value ? await auth.register({ ...login, invitationToken: invitationToken.trim() }) : await auth.login(login)
    emit("success", answer)
  } catch (err) {
    error.value = problem(err)
  } finally {
    busy.value = false
  }
}
</script>
