<template>
  <AppSheet :title="t('hosts.gate.login', { name: hostName(hosts.loginHost) })" body-class="px-4 py-4" test-id="login-prompt" @close="auth.rejectLoginPrompt()">
    <LoginPane cancellable @cancel="auth.rejectLoginPrompt()" />
  </AppSheet>
</template>

<script setup>
import LoginPane from "@/components/auth/LoginPane.vue"
import AppSheet from "@/components/common/sheet/AppSheet.vue"
import { useHostWords } from "@/components/hosts/hostWords"
import { useAuthStore } from "@/stores/auth"
import { useHostsStore } from "@/stores/hosts"
import { useI18n } from "@/utils/i18n"

/** Asks for a login while a request waits for it, on a server that also works without one. */
const { t } = useI18n()
const { hostName } = useHostWords()
const auth = useAuthStore()
const hosts = useHostsStore()
</script>
