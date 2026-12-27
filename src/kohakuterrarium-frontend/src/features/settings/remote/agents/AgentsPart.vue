<template>
  <div class="flex flex-col gap-6" data-place="agents" data-test="remote-agents">
    <p class="-mb-2 kt-text-body text-warm-600 dark:text-warm-300">{{ t("remote.agents.intro") }}</p>

    <SettingsGroup v-if="requests.length" data-place="agents-requests" data-test="agent-requests">
      <SettingsRow v-for="one in requests" :key="one.id" :title="t('remote.ask.waits', { name: one.name })" :hint="one.host" :data-request="one.id">
        <KButton v-if="remote.mayAnswer" size="sm" variant="primary" data-action="answer-agent" @click="remote.answering = one.id">{{ t("remote.ask.answer") }}</KButton>
        <span v-else class="kt-text-caption text-warm-500">{{ t("remote.agents.ask.there") }}</span>
      </SettingsRow>
    </SettingsGroup>

    <SettingsGroup v-if="active" data-place="agents-address" :title="t(isTunnel ? 'remote.agents.openai.title' : 'remote.agents.address.title')" data-test="agents-address">
      <div class="px-4 py-3 flex flex-col gap-2">
        <CommandLine v-if="agents.address && agents.state !== 'opening'" :command="agents.address" />
        <div class="flex items-center gap-4">
          <p class="flex-1 min-w-0 kt-text-caption" :class="STATE_TONES[agents.state] || 'text-warm-500'" data-agents-state>{{ stateText }}</p>
          <KButton size="sm" :disabled="remote.busy" data-control="agents.close" data-action="close-agents" @click="remote.closeForAgents()">{{ t("remote.close") }}</KButton>
        </div>
        <p v-if="agents.way === 'cloudflare_quick'" class="kt-text-caption text-warm-500">{{ t("remote.agents.quickEnds") }}</p>
        <SharedAddress :way="used" />
      </div>
    </SettingsGroup>

    <AddAgent v-if="agents.state === 'open'" />

    <SettingsGroup v-if="agents.agents.length" data-place="agents-list" :title="t('remote.agents.list')">
      <AgentRow v-for="agent in agents.agents" :key="agent.id" :agent="agent" />
    </SettingsGroup>

    <FolderChoice />

    <template v-if="!active">
      <SettingsGroup data-place="agents-ways" :title="t('remote.agents.ways.title')" :description="t('remote.agents.ways.hint')" role="radiogroup">
        <div v-for="one in ways" :key="one.id" :data-agents-way="one.id">
          <button type="button" role="radio" :aria-checked="chosen === one.id" class="w-full px-4 py-3 flex items-start gap-3 text-left bg-transparent border-none cursor-pointer hover:bg-warm-200/60 dark:hover:bg-warm-800/40" :data-control="`agents.way:${one.id}`" @click="chosen = one.id">
            <span class="mt-0.5 shrink-0 kt-text-emphasis" :class="chosen === one.id ? 'i-carbon-radio-button-checked text-iolite dark:text-iolite-light' : 'i-carbon-radio-button text-warm-400'" />
            <span class="flex-1 min-w-0">
              <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100"
                >{{ t(`remote.way.${one.id}`) }}<span v-if="one.experimental" class="chip-amber ml-2">{{ t("remote.experimental") }}</span></span
              >
              <span class="block mt-0.5 kt-text-caption text-warm-500">{{ t(`remote.agents.way.${one.id}`) }}</span>
              <span v-if="one.address" class="block mt-1 kt-text-caption font-mono break-all text-warm-700 dark:text-warm-200">{{ one.address }}</span>
              <span v-if="one.setup" class="block mt-1 kt-text-caption text-warm-500">{{ t("remote.reason.setup_needed") }}</span>
            </span>
          </button>
          <KButton v-if="chosen === one.id && one.fixed && !one.setup" size="sm" variant="ghost" class="mb-2 ml-8" :disabled="remote.busy" :data-control="`agents.set-up-again:${one.id}`" data-action="set-up-again" @click="remote.forgetSetup(one.id)">{{ t("remote.agents.setupAgain") }}</KButton>
          <WaySetup v-if="chosen === one.id && one.missing === 'setup_needed'" class="pt-3 pl-7" :way="one" />
        </div>
      </SettingsGroup>
      <div class="-mt-2 flex items-center gap-3 flex-wrap">
        <KButton variant="primary" :disabled="remote.busy || !ready || Boolean(downloading)" data-control="agents.open" data-action="open-agents" @click="open">{{ t("remote.open") }}</KButton>
        <p class="kt-text-caption" :class="problem ? 'text-coral-shadow dark:text-coral-light' : 'text-warm-500'" data-agents-hint>{{ hint }}</p>
        <SharedAddress v-if="chosen === used?.id" :way="used" />
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import AddAgent from "@/features/settings/remote/agents/AddAgent.vue"
import AgentRow from "@/features/settings/remote/agents/AgentRow.vue"
import FolderChoice from "@/features/settings/remote/agents/FolderChoice.vue"
import { aboutDownload, megabytes } from "@/features/settings/remote/program"
import SharedAddress from "@/features/settings/remote/SharedAddress.vue"
import { stateKey } from "@/features/settings/remote/stateKey"
import WaySetup from "@/features/settings/remote/WaySetup.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"

/** Agents such as ChatGPT that use this computer: folders, a way in, the address, and who was allowed. */
const STATE_TONES = {
  open: "text-aquamarine-shadow dark:text-aquamarine-light",
  waiting: "text-amber-shadow dark:text-amber-light",
}

const { t } = useI18n()
const remote = useRemoteAccessStore()

const agents = computed(() => remote.status.agents)
/** OpenAI's tunnel has no address, and nobody but ChatGPT comes through it. */
const isTunnel = computed(() => agents.value.way === "openai")
const active = computed(() => agents.value.state !== "closed")
const requests = computed(() => agents.value.requests)
const ways = computed(() => remote.status.ways.filter(({ serves }) => serves.includes("agents")))

/** The way the agents come in through, or came in last. */
const used = computed(() => ways.value.find((one) => one.id === agents.value.way))

const chosen = ref(agents.value.way || ways.value.find((one) => one.address)?.id || "")
const way = computed(() => ways.value.find((one) => one.id === chosen.value))
/** The way that opens once its program, which is still missing, is there. */
const opensAfter = ref("")

const downloading = computed(() => typeof way.value?.download?.done === "number" && way.value.download)
const ready = computed(() => agents.value.folders.length && way.value && (way.value.download || !way.value.missing))
const problem = computed(() => {
  const reason = way.value?.download?.reason || (agents.value.way === chosen.value && agents.value.reason) || (way.value?.download ? "" : way.value?.missing)
  return reason && reason !== "setup_needed" ? t(`remote.reason.${reason}`, { detail: agents.value.reason_detail }) : ""
})
const hint = computed(() => {
  if (downloading.value) return t("remote.download.progress", { done: megabytes(downloading.value.done), size: megabytes(downloading.value.size) })
  if (problem.value) return problem.value
  if (!agents.value.folders.length) return t("remote.agents.folderFirst")
  if (!way.value) return t("remote.agents.wayFirst")
  if (way.value.download) return aboutDownload(way.value.download, t)
  if (way.value.missing === "setup_needed") return t("remote.agents.setupFirst")
  return t(way.value.id === "openai" ? "remote.agents.openai.only" : "remote.agents.onlyAllowed")
})
const stateText = computed(() => {
  const { state, reason } = agents.value
  if (state === "waiting" && reason === "open_elsewhere") return t("remote.reason.open_elsewhere")
  if (state === "open" && isTunnel.value) return t("remote.agents.openai.open")
  return t(state === "open" ? "remote.agents.open" : stateKey(state, agents.value.way))
})

async function open() {
  if (!way.value.download) return remote.openForAgents(chosen.value)
  opensAfter.value = chosen.value
  await remote.download(chosen.value)
}

watch(
  () => [way.value?.missing, way.value?.download?.reason],
  ([missing, failed]) => {
    if (!opensAfter.value || chosen.value !== opensAfter.value || failed) return (opensAfter.value = "")
    if (missing) return
    opensAfter.value = ""
    remote.openForAgents(chosen.value)
  },
)
</script>
