<template>
  <SectionShell :title="t('settings.section.remote')" :hint="t('settings.desc.remote')" :error="remote.error" bare>
    <div class="flex flex-col gap-6">
      <SettingsGroup data-place="this-device" v-if="remote.self.device" data-test="remote-device">
        <SettingsRow :title="t('remote.self.title', { name: remote.self.device.name || t('remote.device.unknown') })" :hint="t('remote.self.hint')">
          <KButton size="sm" :disabled="leaving" data-action="leave" @click="leave">{{ t("remote.self.leave") }}</KButton>
        </SettingsRow>
      </SettingsGroup>
      <template v-if="remote.status">
        <SettingsGroup data-place="ways" :title="t('remote.ways.title')" :description="t('remote.ways.hint')" data-test="remote-switch">
          <WayRow v-for="way in remote.status.ways" :key="way.id" :way="way" />
        </SettingsGroup>
        <PairingCard v-if="remote.status.state === 'open'" />
        <SettingsGroup data-place="devices" v-if="remote.status.devices.length" :title="t('remote.devices.title')" :description="t('remote.devices.hint')">
          <DeviceRow v-for="device in remote.status.devices" :key="device.id" :device="device" />
        </SettingsGroup>
        <OtherPages />
        <PublicRequests />
        <p v-if="!remote.self.device" class="kt-text-caption text-warm-500 dark:text-warm-400 leading-relaxed">{{ t("remote.kept") }}</p>
      </template>
    </div>
  </SectionShell>
</template>

<script setup>
import { onMounted, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import SectionShell from "@/features/session/settings/SectionShell.vue"
import DeviceRow from "@/features/settings/remote/DeviceRow.vue"
import OtherPages from "@/features/settings/remote/OtherPages.vue"
import PairingCard from "@/features/settings/remote/PairingCard.vue"
import PublicRequests from "@/features/settings/remote/PublicRequests.vue"
import WayRow from "@/features/settings/remote/WayRow.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { remoteAccessAPI } from "@/features/settings/remote/api"
import { toPairing } from "@/platform/api/refusals"

/** Settings: the switch, codes and devices for whoever runs this KT; on a paired device also leaving. */
const { t } = useI18n()
const remote = useRemoteAccessStore()
const leaving = ref(false)

onMounted(() => {
  if (remote.self.at_computer || remote.self.can_manage) remote.refresh()
})

async function leave() {
  leaving.value = true
  try {
    await remoteAccessAPI.leave()
    toPairing.go()
  } catch (err) {
    remote.error = apiErrorDetail(err)
    leaving.value = false
  }
}
</script>
