<template>
  <SettingsGroup v-if="shows && joining.status" data-place="phone-member" data-test="phone-member">
    <SettingsRow :title="t('phone.member')" :hint="t('phone.member.hint')" :status="note" :tone="tone" :inline="!needsDoor">
      <KButton v-if="needsDoor && !on" size="sm" data-test="phone-member-door" @click="openSettingsSection('sites', { anchor: 'machines-join' })">{{ t("phone.member.toDoor") }}</KButton>
      <el-switch v-else :model-value="on" :loading="busy" :aria-label="t('phone.member')" data-test="phone-member-switch" @change="change" />
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useJoiningStore } from "@/features/settings/lab/joining/joining"
import { mayBeMember, useMember } from "@/features/settings/remote/phone/member"
import { isLoopback } from "@/platform/hosts/address"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { openSettingsSection } from "@/state/settings/settingsNav"

/** In the app, on the page of a computer: have that computer's creatures work on this phone too. */
const { t } = useI18n()
const joining = useJoiningStore()
const { told, begin, end } = useMember()
const shows = mayBeMember() && useAuthStore().mayChangeHost
const busy = ref(false)
const refused = ref(false)

const on = computed(() => told.value.of === window.location.origin)
/** The computer lets no other machine in, or only those on itself. */
const needsDoor = computed(() => !joining.address || isLoopback(new URL(joining.address).hostname))

const note = computed(() => {
  if (refused.value) return t("phone.member.refused")
  if (!on.value) {
    if (needsDoor.value) return t("phone.member.door")
    return told.value.of ? t("phone.member.other", { computer: new URL(told.value.of).host }) : ""
  }
  if (told.value.state === "connected") return t("phone.member.connected", { name: told.value.name })
  if (told.value.state === "failed") return t("phone.member.failed", { why: told.value.why })
  if (told.value.state === "parted") return t("phone.member.parted")
  return told.value.why ? t("phone.member.tries", { why: told.value.why }) : t("phone.member.starting")
})
const tone = computed(() => {
  if (refused.value || (on.value && told.value.state === "failed")) return "error"
  if (!on.value) return "muted"
  if (told.value.state === "connected") return "ok"
  return told.value.why ? "warn" : "muted"
})

async function change() {
  refused.value = false
  if (on.value) return end()
  busy.value = true
  await joining.prepare()
  busy.value = false
  if (joining.token) begin({ address: joining.address, token: joining.token })
  else refused.value = true
}

onMounted(() => shows && joining.start())
onBeforeUnmount(() => shows && joining.stop())
</script>
