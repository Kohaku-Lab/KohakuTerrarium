<template>
  <div ref="pane" class="settings-pane flex flex-col gap-6 max-w-4xl">
    <AddServer v-if="auth.mayChangeHost && ssh.servers" @remove="(server) => (leaving = server)" />
    <template v-if="auth.mayChangeHost && joining.status">
      <JoinSwitch />
      <AddMachine v-if="joining.address" />
    </template>
    <AfarPart v-if="remote.status?.machines" />
    <div v-if="hasMachines" data-place="machines" class="flex flex-col gap-2">
      <div class="flex items-center gap-2">
        <h3 class="flex-1 min-w-0 m-0 kt-text-micro text-warm-500">{{ t("afar.list.title") }}</h3>
        <KButton size="sm" icon="i-carbon-renew" :disabled="refreshing" @click="refresh">{{ t("cluster.settings.refresh") }}</KButton>
      </div>

      <p v-if="hasPaired" class="m-0 kt-text-caption text-warm-500">{{ t("afar.paired.hint") }}</p>

      <MachineCards v-if="isCompact || isNarrow" :sites="cluster.sites" :absent="absent" :paired="own" :logins="logins" @command="onRowCommand" @unblock="onUnblock" @changed="(nodeId, state) => (logins[nodeId] = state)" @remove="removePaired" />

      <div v-else class="overflow-x-auto [container-type:inline-size]">
        <table class="w-full kt-text-body border-collapse min-w-[600px]">
          <thead>
            <tr class="kt-text-micro text-warm-500 border-b border-warm-200 dark:border-warm-700">
              <th class="text-left py-2 px-3">{{ t("cluster.settings.headers.site") }}</th>
              <th class="text-left py-2 px-3 whitespace-nowrap">{{ t("cluster.settings.headers.status") }}</th>
              <th class="text-right py-2 px-3 whitespace-nowrap">{{ t("cluster.settings.headers.creatures") }}</th>
              <th class="text-left py-2 px-3">{{ t("cluster.login.header") }}</th>
              <th class="text-right py-2 px-3">{{ t("cluster.settings.headers.actions") }}</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="site in cluster.sites" :key="site.nodeId">
              <tr :class="line(site.nodeId)" @contextmenu="openRowMenu" class="hover:bg-warm-200/60 dark:hover:bg-warm-800/30">
                <td class="py-2 px-3">
                  <SiteChip :node-id="site.nodeId" always-show />
                </td>
                <td class="py-2 px-3">
                  <span class="inline-flex items-center gap-1 whitespace-nowrap">
                    <span class="w-1.5 h-1.5 rounded-full" :class="machineStatus(site).dot" />
                    <span :class="machineStatus(site).text">{{ t(machineStatus(site).label) }}</span>
                  </span>
                </td>
                <td class="py-2 px-3 text-right text-warm-600 dark:text-warm-300">
                  {{ site.creatures !== null ? site.creatures : "—" }}
                </td>
                <td class="py-2 px-3"><LoginSwitch v-if="!site.isHost" :node-id="site.nodeId" :state="logins[site.nodeId]" @changed="(state) => (logins[site.nodeId] = state)" /></td>
                <td class="py-2 px-3 text-right">
                  <span class="inline-flex items-center gap-2">
                    <RemovePaired v-if="own[site.nodeId]" :machine="own[site.nodeId]" @remove="removePaired" />
                    <MachineMenu v-if="!site.isHost" :node-id="site.nodeId" :older="cluster.older.includes(site.nodeId)" @command="(command) => onRowCommand(command, site)" />
                  </span>
                </td>
              </tr>
              <LoginNoteRow :state="logins[site.nodeId]" :data-test="`login-note-${site.nodeId}`" />
              <NoteRow v-if="clock(site.nodeId)" :data-test="`clock-note-${site.nodeId}`">{{ clock(site.nodeId) }}</NoteRow>
            </template>
            <template v-for="machine in absent" :key="machine.key">
              <tr :class="hasNote(machine) ? '' : ROW_LINE" :data-test="`site-away-${machine.nodeId}`" @contextmenu="openRowMenu">
                <td class="py-2 px-3 text-warm-600 dark:text-warm-300">
                  <span class="flex items-center gap-2"
                    ><span class="i-carbon-cloud-offline shrink-0 kt-text-body text-warm-500" />{{ machineName(machine.nodeId, t) }}<span v-if="machine.paired?.owner && machine.isForeign" class="kt-text-caption text-warm-500">{{ t("ownPhone.of", { name: machine.paired.owner }) }}</span></span
                  >
                </td>
                <td class="py-2 px-3 text-warm-500" data-test="site-absent-status">{{ machine.said }}</td>
                <td class="py-2 px-3 text-right text-warm-500 whitespace-nowrap">{{ machine.sessions.length ? t("machine.sessions", { n: machine.sessions.length }) : "—" }}</td>
                <td class="py-2 px-3"><LoginSwitch v-if="!machine.isForeign" :node-id="machine.nodeId" :state="logins[machine.nodeId]" away /></td>
                <td class="py-2 px-3 text-right">
                  <button v-if="machine.isBlocked" class="kt-text-body px-2 py-0.5 rounded-lg border border-warm-300 dark:border-warm-700 hover:border-iolite hover:text-iolite whitespace-nowrap" data-test="site-unblock" @click="onUnblock(machine.nodeId)">
                    {{ t("cluster.settings.unblock") }}
                  </button>
                  <span v-else class="inline-flex items-center gap-2">
                    <button v-if="machine.disconnectedAt" class="kt-text-body px-2 py-0.5 rounded-lg border border-warm-300 dark:border-warm-700 hover:border-iolite hover:text-iolite whitespace-nowrap" data-test="site-connect-again" @click="onRowCommand('connect', machine)">
                      {{ t("cluster.settings.connectAgain") }}
                    </button>
                    <RemovePaired v-if="machine.paired" :machine="machine.paired" @remove="removePaired" />
                    <MachineMenu v-else :node-id="machine.nodeId" away :disconnected="Boolean(machine.disconnectedAt)" @command="(command) => onRowCommand(command, machine)" />
                  </span>
                </td>
              </tr>
              <LoginNoteRow v-if="!machine.isForeign" :state="logins[machine.nodeId]" :data-test="`login-note-${machine.nodeId}`" />
              <NoteRow v-if="machine.paired?.command"><NewAddress :command="machine.paired.command" /></NoteRow>
              <NoteRow v-if="machine.addressNote" :data-test="`address-note-${machine.nodeId}`">{{ machine.addressNote }}</NoteRow>
            </template>
          </tbody>
        </table>
      </div>

      <div v-if="cluster.error" class="text-coral kt-text-caption">{{ cluster.error }}</div>
    </div>
    <p v-else-if="joining.address || !auth.mayChangeHost" class="kt-text-caption text-warm-500" data-test="no-machines">{{ t("joining.none") }}</p>
    <RemoveServer v-if="leaving" :server="leaving" @close="leaving = null" @removed="serverRemoved" />
    <KnowsCode v-if="knows" :machine="knows" @done="knows = null" />
    <p v-if="!auth.mayChangeHost" class="kt-text-caption text-warm-500" data-test="machines-ask">{{ withContact(t("joining.none.ask")) }}</p>
    <JoinOther v-if="auth.mayChangeHost" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import { openRowMenu } from "@/design/menu/rowMenu"
import KButton from "@/design/ActionButton.vue"
import { useIsNarrow } from "@/design/dom/useIsNarrow"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { addressNote } from "@/features/cluster/addressNote"
import { clockNote } from "@/features/cluster/clockNote"
import { machineName } from "@/state/machines/machineName"
import { machineStatus } from "@/state/machines/machineStatus"
import AfarPart from "@/features/settings/lab/afar/AfarPart.vue"
import KnowsCode from "@/features/settings/lab/afar/KnowsCode.vue"
import NewAddress from "@/features/settings/lab/afar/NewAddress.vue"
import { usePairedMachines } from "@/features/settings/lab/afar/paired"
import RemovePaired from "@/features/settings/lab/afar/RemovePaired.vue"
import JoinOther from "@/features/settings/lab/joined/JoinOther.vue"
import AddMachine from "@/features/settings/lab/joining/AddMachine.vue"
import { useJoiningStore } from "@/features/settings/lab/joining/joining"
import JoinSwitch from "@/features/settings/lab/joining/JoinSwitch.vue"
import LoginNoteRow from "@/features/settings/lab/LoginNoteRow.vue"
import LoginSwitch from "@/features/settings/lab/LoginSwitch.vue"
import MachineCards from "@/features/settings/lab/machines/MachineCards.vue"
import MachineMenu from "@/features/settings/lab/machines/MachineMenu.vue"
import NoteRow from "@/features/settings/lab/machines/NoteRow.vue"
import AddServer from "@/features/settings/lab/ssh/AddServer.vue"
import RemoveServer from "@/features/settings/lab/ssh/RemoveServer.vue"
import { useSshServersStore } from "@/features/settings/lab/ssh/servers"
import { cannotStartAtLogin } from "@/features/settings/lab/startAtLogin"
import { useAuthStore } from "@/platform/hosts/auth"
import { useDensity } from "@/platform/device/useDensity"
import { labAPI } from "@/platform/api/api"
import { useClusterStore } from "@/state/machines/cluster"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import { someoneWorks } from "@/features/graph/model/working"
import { withContact } from "@/platform/hosts/contact"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

const cluster = useClusterStore()
const joining = useJoiningStore()
const remote = useRemoteAccessStore()
const ssh = useSshServersStore()
const auth = useAuthStore()
const { t, locale } = useI18n()
const { isCompact } = useDensity()
const pane = ref(null)
// The table needs so much for what can be done with a machine.
const isNarrow = useIsNarrow(pane, 640)
const { awayShort } = useMachineTexts()
const { own, others } = usePairedMachines()
const refreshing = ref(false)
/** The paired machine just removed that can still come in with the pass code. */
const knows = ref(null)
/** The server reached with SSH that is asked about before it is removed. */
const leaving = ref(null)
const blocked = ref([])
/** Per machine whether it joins again when its user logs in, as it said last. */
const logins = ref({})

/** What the row of a machine says that is not connected. */
function saidOf(machine) {
  if (machine.isBlocked) return t("cluster.settings.isBlocked")
  const isKnown = machine.since || machine.disconnectedAt || machine.newer
  return machine.paired && !isKnown ? machine.paired.said : awayShort(machine)
}

/** The machines that are not connected: those that left, disconnected, blocked, newer and paired ones without a session, and the paired ones of other accounts. */
const absent = computed(() => {
  const away = cluster.away.map((machine) => machine.nodeId)
  const known = [...Object.keys(cluster.disconnected), ...cluster.newer].filter((nodeId) => !cluster.unlisted.includes(nodeId))
  const here = cluster.sites.map((site) => site.nodeId)
  const paired = Object.keys(own.value).filter((nodeId) => !here.includes(nodeId))
  const rest = new Set([...blocked.value, ...known, ...paired].filter((nodeId) => !away.includes(nodeId)))
  const listed = cluster.away.filter(({ nodeId }) => cluster.listed.some((one) => one.nodeId === nodeId) || blocked.value.includes(nodeId) || paired.includes(nodeId))
  const machines = [...listed, ...[...rest].map((nodeId) => ({ nodeId, since: null, sessions: [], disconnectedAt: cluster.disconnected[nodeId] || null }))]
  const mine = machines.map((machine) => {
    const isBlocked = blocked.value.includes(machine.nodeId)
    const paired = own.value[machine.nodeId]
    const one = { ...machine, key: `away:${machine.nodeId}`, newer: cluster.newer.includes(machine.nodeId), isBlocked, paired, addressNote: isBlocked || paired ? "" : addressNote(machine.since, joining.status, t) }
    return { ...one, said: saidOf(one) }
  })
  const foreign = others.value.map((paired) => ({ key: paired.id, nodeId: paired.name, sessions: [], paired, said: paired.said, isForeign: true }))
  return [...mine, ...foreign]
})
const hasPaired = computed(() => Object.keys(own.value).length + others.value.length > 0)
// A machine that comes in through a tunnel is told by the switch first.
watch(
  () => Object.values(own.value).filter((machine) => machine.connected !== cluster.sites.some((site) => site.nodeId === machine.name)).length,
  (n) => n && void cluster.hydrate(),
)

const hasMachines = computed(() => cluster.workerSites.length > 0 || absent.value.length > 0)

/** The line under a machine; one with a note has it under the note. */
const clock = (nodeId) => clockNote(cluster.clocks[nodeId], t, locale.value)
const ROW_LINE = "border-b border-warm-100 dark:border-warm-800"
const line = (nodeId) => (cannotStartAtLogin(logins.value[nodeId]) || clock(nodeId) ? "" : ROW_LINE)
const hasNote = (machine) => Boolean(machine.addressNote || machine.paired?.command || (!machine.isForeign && cannotStartAtLogin(logins.value[machine.nodeId])))

async function readBlocked() {
  try {
    blocked.value = (await labAPI.listBlocked()).blocked || []
  } catch {
    // A server without workers has no list.
    blocked.value = []
  }
}
onMounted(() => {
  void readBlocked()
  if (!auth.mayChangeHost) return
  joining.start()
  ssh.start()
})
onBeforeUnmount(() => {
  joining.stop()
  ssh.stop()
})
useServerChanged(["joining"], readBlocked)
// Its lists are empty where nobody may join.
watch(
  () => joining.isOn,
  () => refresh(),
)

async function readLogins() {
  try {
    logins.value = (await labAPI.startsAtLogin()).workers || {}
  } catch {
    // The switches stay as they were.
  }
}
const machines = computed(() => cluster.sites.map((site) => site.nodeId).join("\n"))
watch(machines, readLogins, { immediate: true })

async function serverRemoved(said) {
  knows.value = said.knows_code
  await cluster.hydrate()
}

async function removePaired({ id, name }) {
  const server = ssh.ofPairing(id)
  if (server) return void (leaving.value = server)
  const removed = await remote.removeMachine(id)
  if (!removed) return
  knows.value = removed.knows_code
  if (!knows.value) ElMessage.success(t("afar.paired.removed", { name }))
  await cluster.hydrate()
}

async function onUnblock(nodeId) {
  try {
    await labAPI.unblockClient(nodeId)
    ElMessage.success(t("cluster.settings.unblocked", { node: nodeId }))
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || e.message || "unblock failed")
  }
  await readBlocked()
}

async function refresh() {
  if (refreshing.value) return
  refreshing.value = true
  try {
    await Promise.all([cluster.hydrate(), readBlocked(), readLogins()])
  } finally {
    refreshing.value = false
  }
}

/** Do what `ask` asks the server for, say `done`, and read the machines again. */
async function change(ask, done, node) {
  try {
    await ask()
    ElMessage.success(t(done, { node }))
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || e.message || String(e))
  }
  await cluster.hydrate()
}

async function onRowCommand(cmd, site) {
  const node = site.nodeId
  if (cmd === "connect") return change(() => labAPI.connectAgain(node), "cluster.settings.connectingAgain", node)
  if (cmd === "remove") return change(() => labAPI.takeOffList(node), "cluster.settings.removed", node)
  if (cmd === "disconnect") {
    if (await someoneWorks({ node: site.nodeId })) {
      try {
        await ElMessageBox.confirm(t("cluster.settings.disconnectConfirm", { node: site.nodeId }), {
          confirmButtonText: t("cluster.settings.disconnect"),
          cancelButtonText: t("common.cancel"),
          type: "warning",
        })
      } catch {
        return
      }
    }
    try {
      const { stays_off: staysOff } = await labAPI.disconnectClient(site.nodeId)
      ElMessage.success(t(staysOff === false ? "cluster.settings.disconnectNoteOlder" : "cluster.settings.disconnected", { node: site.nodeId }))
      await cluster.hydrate()
    } catch (e) {
      ElMessage.error(e?.response?.data?.detail || e.message || "disconnect failed")
    }
  } else if (cmd === "block") {
    try {
      await labAPI.blockClient(site.nodeId, "operator-block")
      ElMessage.success(t("cluster.settings.blocked", { node: site.nodeId }))
      await Promise.all([cluster.hydrate(), readBlocked()])
    } catch (e) {
      ElMessage.error(e?.response?.data?.detail || e.message || "block failed")
    }
  }
}
</script>
