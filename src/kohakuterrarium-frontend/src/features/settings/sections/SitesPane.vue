<template>
  <div class="settings-pane flex flex-col gap-3 max-w-3xl">
    <div v-if="isCompact" class="flex flex-wrap gap-2">
      <KButton icon="i-carbon-add" data-control="machine.add" @click="spawnWizardOpen = true">{{ t("cluster.settings.spawnClient") }}</KButton>
      <KButton icon="i-carbon-renew" :disabled="rotating" @click="onRotateToken">{{ t("cluster.settings.rotateToken") }}</KButton>
      <KButton icon="i-carbon-renew" :disabled="refreshing" @click="refresh">{{ t("cluster.settings.refresh") }}</KButton>
    </div>
    <div v-else class="flex items-center gap-2">
      <p class="kt-text-caption text-warm-400 mb-0 flex-1">
        {{ t("cluster.popover.title") }}
      </p>
      <button class="kt-text-body flex items-center gap-1 px-2 py-1 rounded-lg border border-warm-300 dark:border-warm-700 hover:border-iolite hover:text-iolite" data-control="machine.add" @click="spawnWizardOpen = true">
        <span class="i-carbon-add kt-text-caption" />
        {{ t("cluster.settings.spawnClient") }}
      </button>
      <button class="kt-text-body flex items-center gap-1 px-2 py-1 rounded-lg border border-warm-300 dark:border-warm-700 hover:border-iolite hover:text-iolite" :disabled="rotating" @click="onRotateToken">
        <span class="i-carbon-renew kt-text-caption" :class="rotating ? 'animate-spin' : ''" />
        {{ t("cluster.settings.rotateToken") }}
      </button>
      <button class="kt-text-body flex items-center gap-1 px-2 py-1 rounded-lg border border-warm-300 dark:border-warm-700 hover:border-iolite hover:text-iolite" :disabled="refreshing" @click="refresh">
        <span class="i-carbon-renew kt-text-caption" :class="refreshing ? 'animate-spin' : ''" />
        {{ t("cluster.settings.refresh") }}
      </button>
    </div>

    <div v-if="!cluster.sites.length && !absent.length" class="kt-v2-card p-4 text-center text-warm-400 italic">
      {{ t("cluster.settings.empty") }}
    </div>

    <MachineCards v-else-if="isCompact" :sites="cluster.sites" :absent="absent" :blocked="blocked" :logins="logins" @command="onRowCommand" @unblock="onUnblock" @changed="(nodeId, state) => (logins[nodeId] = state)" />

    <div v-else class="overflow-x-auto [container-type:inline-size]">
      <table class="w-full kt-text-body border-collapse min-w-[600px]">
        <thead>
          <tr class="kt-text-micro uppercase tracking-wider text-warm-500 border-b border-warm-200 dark:border-warm-700">
            <th class="text-left py-2 px-3">{{ t("cluster.settings.headers.site") }}</th>
            <th class="text-left py-2 px-3 whitespace-nowrap">{{ t("cluster.settings.headers.status") }}</th>
            <th class="text-right py-2 px-3 whitespace-nowrap">{{ t("cluster.settings.headers.creatures") }}</th>
            <th class="text-left py-2 px-3">{{ t("cluster.login.header") }}</th>
            <th class="text-right py-2 px-3">{{ t("cluster.settings.headers.actions") }}</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="site in cluster.sites" :key="site.nodeId">
            <tr :class="line(site.nodeId)" class="hover:bg-warm-100/50 dark:hover:bg-warm-800/30">
              <td class="py-2 px-3">
                <SiteChip :node-id="site.nodeId" always-show />
                <span v-if="site.isHost" class="ml-2 text-warm-700 dark:text-warm-200 font-mono kt-text-caption">{{ site.nodeId }}</span>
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
                <MachineMenu v-if="!site.isHost" :node-id="site.nodeId" @command="(command) => onRowCommand(command, site)" />
              </td>
            </tr>
            <LoginNoteRow :state="logins[site.nodeId]" :data-test="`login-note-${site.nodeId}`" />
          </template>
          <template v-for="machine in absent" :key="`away:${machine.nodeId}`">
            <tr :class="line(machine.nodeId)" :data-test="`site-away-${machine.nodeId}`">
              <td class="py-2 px-3 text-warm-600 dark:text-warm-300 font-mono kt-text-caption">
                <span class="flex items-center gap-2"><span class="i-carbon-cloud-offline shrink-0 kt-text-body text-warm-500" />{{ machine.nodeId }}</span>
              </td>
              <td class="py-2 px-3 text-warm-500" data-test="site-absent-status">{{ blocked.includes(machine.nodeId) ? t("cluster.settings.isBlocked") : awayShort(machine) }}</td>
              <td class="py-2 px-3 text-right text-warm-500 whitespace-nowrap">{{ machine.sessions.length ? t("machine.sessions", { n: machine.sessions.length }) : "—" }}</td>
              <td class="py-2 px-3"><LoginSwitch :node-id="machine.nodeId" :state="logins[machine.nodeId]" away /></td>
              <td class="py-2 px-3 text-right">
                <button v-if="blocked.includes(machine.nodeId)" class="kt-text-body px-2 py-0.5 rounded-lg border border-warm-300 dark:border-warm-700 hover:border-iolite hover:text-iolite whitespace-nowrap" data-test="site-unblock" @click="onUnblock(machine.nodeId)">
                  {{ t("cluster.settings.unblock") }}
                </button>
              </td>
            </tr>
            <LoginNoteRow :state="logins[machine.nodeId]" :data-test="`login-note-${machine.nodeId}`" />
          </template>
        </tbody>
      </table>
    </div>

    <div v-if="cluster.error" class="text-coral kt-text-caption">{{ cluster.error }}</div>

    <SpawnClientWizard v-model="spawnWizardOpen" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { useMachineTexts } from "@/features/cluster/away/useMachineTexts"
import { machineStatus } from "@/features/cluster/machineStatus"
import LoginNoteRow from "@/features/settings/lab/LoginNoteRow.vue"
import LoginSwitch from "@/features/settings/lab/LoginSwitch.vue"
import SpawnClientWizard from "@/features/settings/lab/SpawnClientWizard.vue"
import MachineCards from "@/features/settings/lab/machines/MachineCards.vue"
import MachineMenu from "@/features/settings/lab/machines/MachineMenu.vue"
import { cannotStartAtLogin } from "@/features/settings/lab/startAtLogin"
import { useDensity } from "@/platform/device/useDensity"
import { labAPI } from "@/platform/api/api"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useI18n } from "@/platform/i18n/i18n"

const cluster = useClusterStore()
const { t } = useI18n()
const { isCompact } = useDensity()
const { awayShort } = useMachineTexts()
const refreshing = ref(false)
const rotating = ref(false)
const spawnWizardOpen = ref(false)
const blocked = ref([])
/** Per machine whether it joins again when its user logs in, as it said last. */
const logins = ref({})

/** The machines that are not connected: those that left, and blocked ones that never were here. */
const absent = computed(() => {
  const away = cluster.away.map((machine) => machine.nodeId)
  const others = blocked.value.filter((nodeId) => !away.includes(nodeId))
  return [...cluster.away, ...others.map((nodeId) => ({ nodeId, since: null, sessions: [] }))]
})

/** The line under a machine; one with a note has it under the note. */
const line = (nodeId) => (cannotStartAtLogin(logins.value[nodeId]) ? "" : "border-b border-warm-100 dark:border-warm-800")

async function readBlocked() {
  try {
    blocked.value = (await labAPI.listBlocked()).blocked || []
  } catch {
    // A server without workers has no list.
    blocked.value = []
  }
}
onMounted(readBlocked)

async function readLogins() {
  try {
    logins.value = (await labAPI.startsAtLogin()).workers || {}
  } catch {
    // The switches stay as they were.
  }
}
const machines = computed(() => cluster.sites.map((site) => site.nodeId).join("\n"))
watch(machines, readLogins, { immediate: true })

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

async function onRowCommand(cmd, site) {
  if (cmd === "disconnect") {
    try {
      await ElMessageBox.confirm(t("cluster.settings.disconnectConfirm", { node: site.nodeId }), {
        confirmButtonText: t("cluster.settings.disconnect"),
        cancelButtonText: t("common.cancel"),
        type: "warning",
      })
    } catch {
      return
    }
    try {
      await labAPI.disconnectClient(site.nodeId)
      ElMessage.success(t("cluster.settings.disconnected", { node: site.nodeId }))
      await cluster.hydrate()
    } catch (e) {
      ElMessage.error(e?.response?.data?.detail || e.message || "disconnect failed")
    }
  } else if (cmd === "block") {
    try {
      await ElMessageBox.confirm(t("cluster.settings.blockConfirm", { node: site.nodeId }), {
        confirmButtonText: t("cluster.settings.block"),
        cancelButtonText: t("common.cancel"),
        type: "warning",
      })
    } catch {
      return
    }
    try {
      await labAPI.blockClient(site.nodeId, "operator-block")
      ElMessage.success(t("cluster.settings.blocked", { node: site.nodeId }))
      await Promise.all([cluster.hydrate(), readBlocked()])
    } catch (e) {
      ElMessage.error(e?.response?.data?.detail || e.message || "block failed")
    }
  }
}

async function onRotateToken() {
  try {
    await ElMessageBox.confirm(t("cluster.settings.rotateConfirm"), {
      confirmButtonText: t("cluster.settings.rotateToken"),
      cancelButtonText: t("common.cancel"),
      type: "warning",
    })
  } catch {
    return
  }
  rotating.value = true
  try {
    const r = await labAPI.rotatePairingToken()
    ElMessage.success(t("cluster.settings.tokenRotated"))
    spawnWizardOpen.value = true
    // Store the new token on the cluster store so the wizard can show it.
    cluster.setLatestToken?.(r.token)
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || e.message || "rotate failed")
  } finally {
    rotating.value = false
  }
}
</script>
