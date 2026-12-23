<template>
  <AppSheet :title="t('hosts.admin.title')" body-class="px-4 py-4" test-id="admin-token" @close="auth.rejectAdminPrompt()">
    <TokenField :label="t('hosts.admin.label')" :hint="t('hosts.admin.hint')" :action="t('hosts.admin.go')" :test="save" test-id="admin-token" />
  </AppSheet>
</template>

<script setup>
import AppSheet from "@/design/sheet/AppSheet.vue"
import TokenField from "@/features/accounts/hosts/fields/TokenField.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** Asks for the admin token while a change waits for it; the change goes on once the token is right. */
const auth = useAuthStore()
const { t } = useI18n()

async function save(token) {
  if (!(await auth.submitAdminToken(token))) return t("hosts.token.wrong")
  auth.resolveAdminPrompt()
}
</script>
