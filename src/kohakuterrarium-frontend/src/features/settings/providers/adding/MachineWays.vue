<template>
  <SettingsGroup v-if="!providers.usable('codex')" :title="t('settings.providers.oauthTitle')" data-place="subscriptions" data-test="machine-ways">
    <SettingsRow :title="t('providers.name.codex')" :hint="t('connect.codex.way')" inline>
      <KButton size="sm" variant="primary" data-control="subscription.sign-in:codex" @click="signing = true">{{ t("settings.oauth.login") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
  <CodexLoginModal :open="signing" :node="providers.node" @close="signing = false" @done="signedIn" />
</template>

<script setup>
import { ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import CodexLoginModal from "@/features/settings/providers/CodexLoginModal.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The subscriptions one can sign in to on another machine than the host, whose own setup looks for more. Emits `added` after it. */
const props = defineProps({ providers: { type: Object, required: true } }) // of `useProviders`
const emit = defineEmits(["added"])

const { t } = useI18n()
const signing = ref(false)
async function signedIn() {
  signing.value = false
  await props.providers.signedIn()
  emit("added")
}
</script>
