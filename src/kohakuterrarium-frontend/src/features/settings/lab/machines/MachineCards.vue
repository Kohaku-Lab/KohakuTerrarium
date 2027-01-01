<template>
  <ul class="kt-v2-card m-0 p-0 list-none overflow-hidden divide-y divide-[var(--v2-line)]">
    <li v-for="machine in machines" :key="machine.key" class="px-4 py-3 flex flex-col gap-1" :data-test="machine.test" @contextmenu="openRowMenu">
      <div class="flex items-center gap-3">
        <span class="shrink-0 w-4 h-4" :class="machine.icon" aria-hidden="true" />
        <div class="flex-1 min-w-0">
          <div class="kt-text-body font-medium text-warm-800 dark:text-warm-100 [overflow-wrap:anywhere]">{{ machineName(machine.nodeId, t) }}</div>
          <div v-if="machine.owner" class="kt-text-caption text-warm-500">{{ t("ownPhone.of", { name: machine.owner }) }}</div>
          <div class="kt-text-caption text-warm-500">
            <span :class="machine.tone" :data-test="machine.away ? 'site-absent-status' : undefined">{{ machine.status }}</span
            ><template v-if="machine.count"> · {{ machine.count }}</template>
          </div>
        </div>
        <RemovePaired v-if="machine.paired && !machine.blocked" :machine="machine.paired" @remove="(paired) => $emit('remove', paired)" />
        <MachineMenu v-if="machine.connected" :node-id="machine.nodeId" :older="cluster.older.includes(machine.nodeId)" @command="(command) => $emit('command', command, machine.site)" />
        <KButton v-if="machine.blocked" size="sm" data-test="site-unblock" @click="$emit('unblock', machine.nodeId)">{{ t("cluster.settings.unblock") }}</KButton>
        <KButton v-else-if="machine.disconnected" size="sm" data-test="site-connect-again" @click="$emit('command', 'connect', machine)">{{ t("cluster.settings.connectAgain") }}</KButton>
        <MachineMenu v-if="machine.away && !machine.blocked && !machine.paired" :node-id="machine.nodeId" away :disconnected="machine.disconnected" @command="(command) => $emit('command', command, machine)" />
      </div>
      <p v-if="machine.clock" class="m-0 pl-7 kt-text-caption text-warm-500" :data-test="`clock-note-${machine.nodeId}`">{{ machine.clock }}</p>
      <p v-if="machine.address" class="m-0 pl-7 kt-text-caption text-warm-500" :data-test="`address-note-${machine.nodeId}`">{{ machine.address }}</p>
      <NewAddress v-if="machine.paired?.command" class="pl-7" :command="machine.paired.command" />
      <div v-if="logins[machine.nodeId] && !machine.foreign" class="flex items-center gap-3 pl-7">
        <div class="flex-1 min-w-0">
          <div class="kt-text-body text-warm-700 dark:text-warm-200">{{ t("cluster.login.header") }}</div>
          <div v-if="machine.why" :class="['kt-text-caption', logins[machine.nodeId].gone ? 'text-amber-shadow dark:text-amber-light' : 'text-warm-500']">{{ machine.why }}</div>
        </div>
        <LoginSwitch v-if="logins[machine.nodeId].supported" bare class="shrink-0" :node-id="machine.nodeId" :state="logins[machine.nodeId]" :away="machine.away" @changed="(state) => $emit('changed', machine.nodeId, state)" />
      </div>
    </li>
  </ul>
</template>

<script setup>
import { computed } from "vue"

import { openRowMenu } from "@/design/menu/rowMenu"
import KButton from "@/design/ActionButton.vue"
import { clockNote } from "@/features/cluster/clockNote"
import { machineName } from "@/state/machines/machineName"
import { machineStatus } from "@/state/machines/machineStatus"
import { useClusterStore } from "@/state/machines/cluster"
import LoginSwitch from "@/features/settings/lab/LoginSwitch.vue"
import NewAddress from "@/features/settings/lab/afar/NewAddress.vue"
import RemovePaired from "@/features/settings/lab/afar/RemovePaired.vue"
import MachineMenu from "@/features/settings/lab/machines/MachineMenu.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The machines of the lab on a touch screen, one under the other in the width
 * of the page: the connected `sites`, then the `absent` ones, each with its
 * status, what can be done with it (`paired`, by name, is removed for good), whether its clock is wrong, whether it knows only a former
 * address of this computer and whether it starts at login.
 */
const props = defineProps({
  sites: { type: Array, required: true },
  absent: { type: Array, required: true },
  paired: { type: Object, default: () => ({}) },
  logins: { type: Object, required: true },
})
defineEmits(["command", "unblock", "changed", "remove"])

const { t, locale } = useI18n()
const cluster = useClusterStore()

/** What to know about its start at login, or "". */
function loginNote(nodeId, away) {
  const state = props.logins[nodeId]
  if (!state) return ""
  if (!state.supported) return t("cluster.login.linux")
  if (state.gone) return t("cluster.login.gone")
  return away ? t("cluster.login.away") : ""
}

const connected = computed(() =>
  props.sites.map((site) => ({
    key: site.nodeId,
    nodeId: site.nodeId,
    site,
    connected: !site.isHost,
    paired: props.paired[site.nodeId],
    away: false,
    icon: site.isHost ? "i-carbon-home text-warm-500" : "i-carbon-bare-metal-server text-warm-500",
    status: t(machineStatus(site).label),
    tone: machineStatus(site).text,
    count: site.creatures === null ? "" : t("common.fact", { label: t("cluster.settings.headers.creatures"), value: site.creatures }),
    why: loginNote(site.nodeId, false),
    clock: clockNote(cluster.clocks[site.nodeId], t, locale.value),
    test: `site-${site.nodeId}`,
  })),
)
const gone = computed(() =>
  props.absent.map((machine) => {
    return {
      key: machine.key,
      nodeId: machine.nodeId,
      away: true,
      blocked: machine.isBlocked,
      paired: machine.paired,
      foreign: machine.isForeign,
      owner: machine.isForeign ? machine.paired.owner : "",
      disconnected: Boolean(machine.disconnectedAt),
      icon: "i-carbon-cloud-offline text-warm-500",
      status: machine.said,
      tone: "",
      count: machine.sessions.length ? t("machine.sessions", { n: machine.sessions.length }) : "",
      why: loginNote(machine.nodeId, true),
      address: machine.addressNote,
      test: `site-away-${machine.nodeId}`,
    }
  }),
)
const machines = computed(() => [...connected.value, ...gone.value])
</script>
