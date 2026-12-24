<template>
  <AppSheet :title="title" body-class="px-4 py-4" test-id="login-prompt" @close="auth.rejectLoginPrompt()">
    <LoginPane v-model:registering="registering" cancellable @cancel="auth.rejectLoginPrompt()" />
  </AppSheet>
</template>

<script setup>
import { computed, ref } from "vue"

import LoginPane from "@/features/accounts/auth/LoginPane.vue"
import AppSheet from "@/design/sheet/AppSheet.vue"
import { useHostWords } from "@/features/accounts/hosts/hostWords"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"

/** Asks for a login while a request waits for it, on a server that also works without one. */
const { t } = useI18n()
const { hostName } = useHostWords()
const auth = useAuthStore()
const hosts = useHostsStore()
const registering = ref(false)
const asks = computed(() => (!registering.value ? "login" : auth.firstAdmin === "make" ? "firstAdmin" : "register"))
const title = computed(() => t(`hosts.gate.${asks.value}`, { name: hostName(hosts.loginHost) }))
</script>
