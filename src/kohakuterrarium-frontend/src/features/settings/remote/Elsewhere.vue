<template>
  <SettingsRow v-for="one in addresses" :key="one.address" :title="t(`remote.way.${one.way}`)" :hint="t('remote.elsewhere.hint')" :data-elsewhere="one.way">
    <template #detail>
      <div class="kt-text-caption mt-1 font-mono break-all text-warm-700 dark:text-warm-200">{{ one.address }}</div>
    </template>
    <KButton size="sm" :disabled="going" data-action="elsewhere" @click="go(one.address)">{{ t("remote.open") }}</KButton>
  </SettingsRow>
</template>

<script setup>
import { onMounted, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { reasonOf } from "@/platform/api/refusals"
import { useI18n } from "@/platform/i18n/i18n"
import { remoteAccessAPI } from "@/state/remote/api"
import { openNow } from "@/state/remote/openings"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"

/** On a paired device: the other open addresses of this KT, which take it without pairing again. */
const { t } = useI18n()
const remote = useRemoteAccessStore()
const addresses = ref([])
const going = ref(false)

async function look() {
  const self = await remoteAccessAPI.self().catch(() => null)
  if (self) addresses.value = self.elsewhere || []
}
onMounted(look)
watch(
  () =>
    openNow(remote.status)
      .map((one) => one.address)
      .join(),
  look,
)

async function go(address) {
  going.value = true
  try {
    window.location.assign((await remoteAccessAPI.elsewhere(address)).link)
  } catch (err) {
    remote.error = reasonOf(err) || apiErrorDetail(err)
    look()
  } finally {
    going.value = false
  }
}
</script>
