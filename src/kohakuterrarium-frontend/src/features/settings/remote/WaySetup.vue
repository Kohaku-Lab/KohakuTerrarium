<template>
  <form class="px-4 pb-4 flex flex-col items-start gap-3" :data-setup="setup.step" @submit.prevent="submit">
    <template v-if="setup.step === 'login'">
      <p class="kt-text-caption text-warm-500">{{ t("remote.setup.login.hint") }}</p>
      <p v-if="setup.link" class="kt-text-caption text-warm-500">
        {{ t("remote.setup.login.link") }}
        <a :href="setup.link" target="_blank" rel="noopener noreferrer" class="text-iolite dark:text-iolite-light break-all" data-login-link>{{ t("remote.setup.login.page") }}</a>
      </p>
    </template>
    <template v-else-if="setup.step === 'name'">
      <label class="w-full max-w-md kt-text-caption text-warm-500 flex flex-col gap-1">
        {{ t("remote.setup.name.label") }}
        <el-input v-model="name" size="small" placeholder="kt.example.com" spellcheck="false" autocomplete="off" data-control="way.name" data-field="name" />
      </label>
    </template>
    <template v-else-if="setup.step === 'tunnel'">
      <div class="kt-text-caption text-warm-500">
        {{ t("remote.setup.tunnel.hint") }}
        <a v-for="page in OPENAI_PAGES" :key="page" :href="`https://${page}`" target="_blank" rel="noopener noreferrer" class="block text-iolite dark:text-iolite-light break-all">{{ page }}</a>
      </div>
      <label class="w-full max-w-md kt-text-caption text-warm-500 flex flex-col gap-1">
        {{ t("remote.setup.tunnel.id") }}
        <el-input v-model="name" size="small" placeholder="tunnel_…" spellcheck="false" autocomplete="off" data-control="way.name" data-field="name" />
      </label>
      <label class="w-full max-w-md kt-text-caption text-warm-500 flex flex-col gap-1">
        {{ t("remote.setup.key.label") }}
        <el-input v-model="key" size="small" type="password" autocomplete="off" data-control="way.key" data-field="key" />
      </label>
      <label class="w-full max-w-md kt-text-caption text-warm-500 flex flex-col gap-1">
        {{ t("remote.setup.tunnel.program") }}
        <el-input v-model="program" size="small" spellcheck="false" autocomplete="off" data-control="way.program" data-field="program" />
      </label>
    </template>
    <template v-else>
      <p class="kt-text-caption text-warm-500">
        {{ t("remote.setup.key.hint") }}
        <a href="https://dashboard.ngrok.com/get-started/your-authtoken" target="_blank" rel="noopener noreferrer" class="text-iolite dark:text-iolite-light">dashboard.ngrok.com</a>
      </p>
      <label class="w-full max-w-md kt-text-caption text-warm-500 flex flex-col gap-1">
        {{ t("remote.setup.key.label") }}
        <el-input v-model="key" size="small" type="password" autocomplete="off" data-control="way.key" data-field="key" />
      </label>
      <label class="w-full max-w-md kt-text-caption text-warm-500 flex flex-col gap-1">
        {{ t("remote.setup.key.name") }}
        <el-input v-model="name" size="small" spellcheck="false" autocomplete="off" data-control="way.name" data-field="name" />
      </label>
    </template>
    <p v-if="problem" class="kt-text-caption text-[var(--kg-ink-coral)]" role="alert" data-setup-problem>{{ problem }}</p>
    <KButton size="sm" type="submit" variant="primary" :disabled="remote.busy || setup.busy || !filled" data-control="way.send" data-action="setup">{{ setup.busy ? t("remote.setup.busy") : t(`remote.setup.${setup.step}.do`) }}</KButton>
  </form>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"

/** The open step of setting up a fixed address: log in, choose a name, or paste a key. */
const props = defineProps({ way: { type: Object, required: true } })

const OPENAI_PAGES = ["platform.openai.com/settings/organization/tunnels", "platform.openai.com/settings/organization/api-keys", "github.com/openai/tunnel-client/releases/latest"]
const NEEDED = { login: [], name: ["name"], key: ["key"], tunnel: ["name", "key"] }

const { t } = useI18n()
const remote = useRemoteAccessStore()
const name = ref("")
const key = ref("")
const program = ref("")
const refused = ref("")

const setup = computed(() => props.way.setup)
const problem = computed(() => refused.value || (setup.value.reason ? t(`remote.reason.${setup.value.reason}`, { detail: setup.value.detail }) : ""))
const filled = computed(() => {
  const typed = { name: name.value, key: key.value }
  return NEEDED[setup.value.step].every((field) => typed[field].trim())
})

async function submit() {
  refused.value = ""
  if (setup.value.step === "login") return remote.logIn(props.way.id)
  if (await remote.setUp(props.way.id, { name: name.value, key: key.value, program: program.value })) {
    key.value = ""
    return
  }
  // Said next to the field instead of at the top of the page.
  refused.value = remote.error
  remote.error = ""
}
</script>
