<template>
  <div class="flex flex-col gap-6" data-test="machines-afar">
    <SettingsGroup data-place="machines-afar" :title="t('afar.title')" :description="t('afar.hint')">
      <WayRow v-for="way in ways" :key="way.id" :way="way" for-machines />
    </SettingsGroup>
    <PairMachine v-if="side.state === 'open'" />
    <PairedMachines v-if="side.machines.length" />
  </div>
</template>

<script setup>
import { computed } from "vue"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import PairedMachines from "@/features/settings/lab/afar/PairedMachines.vue"
import PairMachine from "@/features/settings/lab/afar/PairMachine.vue"
import WayRow from "@/features/settings/remote/WayRow.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import "@/platform/i18n/settingsTexts"

/** The way in for computers of other networks: a tunnel, a code for each, and those that have a key. */
const { t } = useI18n()
const remote = useRemoteAccessStore()
const side = computed(() => remote.status.machines)
const ways = computed(() => remote.status.ways.filter(({ serves }) => serves.includes("machines")))
</script>
