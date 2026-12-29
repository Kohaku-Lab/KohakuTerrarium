<template>
  <SectionShell :title="t('settings.section.remote')" :hint="t('settings.desc.remote')" :error="remote.error" bare>
    <template #aside><LessonEntry :id="app ? 'to-computer' : 'outside'" /></template>
    <div class="flex flex-col gap-6">
      <AppPlace v-if="app" />
      <AtHandRows v-if="app" />
      <MemberRow v-if="app" />
      <PermitRows v-if="app" />
      <SettingsGroup v-if="remote.self.device" data-place="this-device" data-test="remote-device">
        <SettingsRow :title="t('remote.self.title', { name: remote.self.device.name || t('remote.device.unknown') })" :hint="t('remote.self.hint')">
          <KButton size="sm" :disabled="leaving" data-action="leave" @click="leave">{{ t("remote.self.leave") }}</KButton>
        </SettingsRow>
        <Elsewhere v-if="!app" />
      </SettingsGroup>
      <OwnPhone v-if="ownPhone" />
      <LoadingLine v-if="!remote.status && !remote.error && manages" />
      <template v-if="remote.status">
        <div :aria-label="t('settings.section.remote')" role="tablist" class="grid grid-cols-2 gap-1 p-1 md:self-start md:min-w-80 rounded-xl bg-warm-200/60 dark:bg-warm-800/70">
          <button v-for="one in parts" :key="one" type="button" role="tab" :aria-selected="part === one" class="h-8 max-md:h-11 px-4 max-md:px-2 border-none rounded-lg cursor-pointer kt-text-body truncate" :class="part === one ? 'kt-v2-panel shadow-sm font-medium text-warm-800 dark:text-warm-100' : 'bg-transparent text-warm-600 dark:text-warm-400'" :data-part="one" :data-control="{ agents: 'agents.part' }[one]" @click="part = one">
            {{ t(`remote.part.${one}`) }}<span v-if="one === 'agents' && agents" class="ml-1.5 text-warm-500">{{ agents }}</span
            ><span v-if="one === 'agents' && waiting" class="inline-block ml-1.5 w-2 h-2 rounded-full bg-amber" data-waiting />
          </button>
        </div>
        <AgentsPart v-if="part === 'agents'" />
        <template v-else>
          <MachineWaits @start="startOn = $event" />
          <NewSession v-if="startOn" :initial-node="startOn" @close="startOn = ''" @started="places.needsAddress = false" />
          <PairingCard v-if="remote.status.state === 'open'" ref="pairing" />
          <SettingsGroup data-place="ways" :title="t('remote.ways.title')" :description="t('remote.ways.hint')" data-test="remote-switch">
            <WayRow v-for="way in ways" :key="way.id" :way="way" />
          </SettingsGroup>
          <SettingsGroup v-if="remote.status.devices.length" data-place="devices" :title="t('remote.devices.title')" :description="t('remote.devices.hint')">
            <DeviceRow v-for="device in remote.status.devices" :key="device.id" :device="device" :busy="remote.busy" @remove="remote.removeDevice(device.id)" />
          </SettingsGroup>
          <PublicRequests />
          <p v-if="!remote.self.device" class="kt-text-caption text-warm-500 leading-relaxed">{{ t("remote.kept") }}</p>
          <SettingsFold v-if="remote.status.pages?.offered" :inside="[t('remote.pages.title')]" :places="['other-pages']" :needed="pageWaits"><OtherPages /></SettingsFold>
        </template>
      </template>
    </div>
  </SectionShell>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import LoadingLine from "@/design/LoadingLine.vue"
import SectionShell from "@/design/settings/SectionShell.vue"
import AtHandRows from "@/features/settings/remote/AtHandRows.vue"
import AppPlace from "@/features/settings/remote/AppPlace.vue"
import AgentsPart from "@/features/settings/remote/agents/AgentsPart.vue"
import DeviceRow from "@/features/settings/remote/DeviceRow.vue"
import Elsewhere from "@/features/settings/remote/Elsewhere.vue"
import OwnPhone from "@/features/settings/remote/OwnPhone.vue"
import MemberRow from "@/features/settings/remote/phone/MemberRow.vue"
import PermitRows from "@/features/settings/remote/phone/PermitRows.vue"
import OtherPages from "@/features/settings/remote/OtherPages.vue"
import PairingCard from "@/features/settings/remote/PairingCard.vue"
import PublicRequests from "@/features/settings/remote/PublicRequests.vue"
import WayRow from "@/features/settings/remote/WayRow.vue"
import SettingsFold from "@/features/settings/layout/SettingsFold.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import LessonEntry from "@/features/pointing/lessons/LessonEntry.vue"
import NewSession from "@/features/newSession/NewSession.vue"
import MachineWaits from "@/features/worksAt/MachineWaits.vue"
import { askedAnchor } from "@/state/settings/settingsNav"
import { inPhoneApp } from "@/platform/device/phoneApp"
import { bringsOwnPhone } from "@/state/remote/ownPhone"
import { usePlacesStore } from "@/state/places/places"
import { openNow } from "@/state/remote/openings"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { remoteAccessAPI } from "@/state/remote/api"
import { toPairing } from "@/platform/api/refusals"

/** Settings: the switch, codes and devices for whoever runs this KT; on a paired device also leaving. */
const { t } = useI18n()
const remote = useRemoteAccessStore()
const places = usePlacesStore()
const leaving = ref(false)
const pairing = ref(null)
const app = inPhoneApp()
const ownPhone = computed(bringsOwnPhone)
/** An older server has no part for agents. */
const parts = computed(() => (remote.status.agents ? ["devices", "agents"] : ["devices"]))
const ways = computed(() => remote.status.ways.filter(({ serves }) => !serves || serves.includes("devices")))
const part = ref("devices")
/** The machine that a new session was asked for on. */
const startOn = ref("")
const agents = computed(() => remote.status.agents?.agents.length)
/** A page of another website asks to come in, or was refused. */
const pageWaits = computed(() => Boolean(remote.status.request?.page || remote.status.pages?.refused || remote.status.pages?.code))
const waiting = computed(() => remote.status.agents?.requests.length > 0)

watch(
  askedAnchor,
  (anchor) => {
    if (anchor) part.value = anchor.startsWith("agents") ? "agents" : "devices"
  },
  { immediate: true },
)

// Whoever opens a way needs its code next, also from further down the page.
watch(
  () => remote.status && openNow(remote.status).length,
  async (now, before) => {
    if (before == null || !(now > before)) return
    await nextTick()
    pairing.value?.$el.scrollIntoView?.({ block: "nearest" })
  },
)

const manages = computed(() => remote.self.can_manage || (remote.self.at_computer && !ownPhone.value))
onMounted(() => {
  if (manages.value) remote.refresh()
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
