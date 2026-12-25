<template>
  <AppSheet :title="name" :depth="ctx.sheetDepth.value" :close-label="t('close')" test-id="phone-agent-sheet" @close="ctx.closeSheet()" @back="ctx.backSheet()">
    <template #title>
      <span class="flex-1 min-w-0 flex items-center gap-2">
        <CreatureMark :state="row?.state || 'stopped'" />
        <span class="truncate text-[15px] font-semibold text-warm-800 dark:text-warm-100">{{ name }}</span>
        <span v-if="row?.privileged" class="i-carbon-security text-iolite shrink-0" />
        <GuestMark v-if="row?.guest" />
      </span>
    </template>
    <div v-if="!row" class="px-4 py-8 text-center text-sm text-warm-400">{{ t("status.none.agents") }}</div>
    <template v-else>
      <div v-if="error" class="mx-4 mt-3 text-xs text-coral" role="alert">{{ error }}</div>
      <div class="px-4 py-2 text-sm">
        <div class="kt-v2-line flex items-center justify-between gap-3 py-2.5 border-b">
          <span class="text-warm-500">{{ t("phone.status") }}</span>
          <span class="px-2 py-0.5 rounded text-xs" :class="STATE_TONE[row?.state || 'stopped']" data-test="phone-agent-state">{{ stateText }}</span>
        </div>
        <ReturnFailed v-if="row.absence.notBack" touch class="kt-v2-line py-2.5 border-b" :failed="row.absence.notBack" @done="ctx.refresh()" />
        <div v-if="row.guest" class="kt-v2-line flex items-center justify-between gap-3 py-2.5 border-b text-warm-500">{{ it("guests.markHint") }}</div>
        <div v-else-if="row.status === 'away'" class="kt-v2-line flex items-center justify-between gap-3 py-2.5 border-b">
          <span class="text-warm-500 shrink-0">{{ t("phone.model") }}</span>
          <span class="truncate font-mono text-xs text-warm-500">{{ nameOfModel(row.model) || "—" }}</span>
        </div>
        <button v-else type="button" class="kt-v2-line border-x-0 border-t-0 w-full min-h-12 flex items-center justify-between gap-3 py-2.5 border-b text-left" data-test="phone-agent-model" @click="ctx.openSheet('model', { agent: name })">
          <span class="text-warm-500 shrink-0">{{ t("phone.model") }}</span>
          <span class="flex items-center gap-1 min-w-0 font-mono text-xs text-iolite dark:text-iolite-light"
            ><span class="truncate">{{ nameOfModel(row.model) || t("phone.noModel") }}</span
            ><span class="i-carbon-chevron-right text-warm-400 shrink-0"
          /></span>
        </button>
        <div class="kt-v2-line flex items-center justify-between gap-3 py-2.5 border-b">
          <span class="text-warm-500">{{ t("phone.tokens") }}</span>
          <span class="font-mono text-warm-700 dark:text-warm-200">{{ formatTokens(row.tokens) }}</span>
        </div>
        <button v-if="creature && ctx.canRenameCreature(creature)" type="button" class="kt-v2-line border-x-0 border-t-0 w-full min-h-12 flex items-center justify-between gap-3 py-2.5 border-b text-left text-warm-500" :disabled="busy" data-test="phone-agent-rename" @click="rename">{{ it("lab.history.rename") }}<span class="i-carbon-chevron-right text-warm-400 shrink-0" /></button>
        <button v-if="creature && ctx.canChangeLook(creature)" type="button" class="kt-v2-line border-x-0 border-t-0 w-full min-h-12 flex items-center justify-between gap-3 py-2 border-b text-left" data-test="phone-agent-look" @click="ctx.changeLook(creature)">
          <span class="text-warm-500">{{ it("looks.change") }}</span>
          <span class="flex items-center gap-1"><LookFace chosen :id="creature.look" :size="30" /><span class="i-carbon-chevron-right text-warm-400 shrink-0" /></span>
        </button>
        <button v-if="creature && ctx.canBecomeTwo(creature)" type="button" class="kt-v2-line border-x-0 border-t-0 w-full min-h-12 flex items-center justify-between gap-3 py-2.5 border-b text-left text-warm-500" data-test="phone-agent-bud" @click="ctx.becomeTwo(creature)">{{ it("budding.menu") }}<span class="i-carbon-chevron-right text-warm-400 shrink-0" /></button>
        <button v-if="creature?.bud_of && ctx.canBecomeTwo(creature)" type="button" class="kt-v2-line border-x-0 border-t-0 w-full min-h-12 flex items-center justify-between gap-3 py-2.5 border-b text-left text-warm-500" :disabled="busy" data-test="phone-agent-give-back" @click="takeBack">{{ it("budding.giveBack", { of: creature.bud_of.name }) }}<span class="i-carbon-chevron-right text-warm-400 shrink-0" /></button>
        <button type="button" class="kt-v2-line border-x-0 border-t-0 w-full min-h-12 flex items-center justify-between gap-3 py-2.5 border-b text-left text-warm-500" data-test="phone-agent-links" @click="ctx.openSheet('links', { kind: 'creature', id: row.id })">{{ it("touch.graph.links") }}<span class="i-carbon-chevron-right text-warm-400 shrink-0" /></button>
        <div class="flex items-center justify-between gap-3 py-2.5">
          <span class="text-warm-500">{{ t("phone.job") }}</span>
          <span class="min-w-0 truncate text-warm-700 dark:text-warm-200">
            <span v-if="row.job" class="inline-flex items-center gap-1"><span class="i-carbon-circle-dash animate-spin text-aquamarine" />{{ row.job.name }}</span>
            <span v-else class="text-warm-400">—</span>
          </span>
        </div>
      </div>
    </template>
    <template v-if="row" #footer>
      <div class="flex gap-3">
        <button v-if="row.action === 'stop'" type="button" class="kt-v2-b flex-1 h-11 rounded-xl border border-coral/40 text-coral text-[15px] disabled:opacity-40" :disabled="busy" data-test="phone-agent-stop" @click="lifecycle('stop')">{{ t("status.stop") }}</button>
        <button v-else-if="row.action === 'start'" type="button" class="kt-v2-b flex-1 h-11 rounded-xl border border-aquamarine/50 text-aquamarine-shadow dark:text-aquamarine-light text-[15px] disabled:opacity-40" :disabled="busy" data-test="phone-agent-start" @click="lifecycle('start')">{{ t("status.start") }}</button>
        <button type="button" class="flex-1 h-11 rounded-xl bg-iolite text-white text-[15px]" data-test="phone-agent-chat" @click="openChat">{{ t("status.openChat") }}</button>
      </div>
    </template>
  </AppSheet>
</template>

<script setup>
import { computed, ref } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { useGiveBack } from "@/features/budding/useGiveBack"
import CreatureMark from "@/design/CreatureMark.vue"
import { askName } from "@/design/dialog/askName"
import GuestMark from "@/design/GuestMark.vue"
import ReturnFailed from "@/features/cluster/away/ReturnFailed.vue"
import { useMachineTexts } from "@/features/cluster/away/useMachineTexts"
import LookFace from "@/features/looks/figure/LookFace.vue"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { agentRows, STATE_TONE } from "@/features/session/model/status/statusModel"
import { formatTokens } from "@/design/format/usage"
import { useV2T } from "@/features/session/model/v2Strings"
import { terrariumAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** One agent on a phone: status, model (opens the model sheet), tokens, name, look, becoming two and job; start or stop it, or open its chat. */
const nameOfModel = useModelNames()
const props = defineProps({ name: { type: String, required: true } })

const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()
const { absentLine } = useMachineTexts()
const stateText = computed(() => {
  const state = row.value?.state || "stopped"
  if (state === "away") return absentLine(row.value.absence)
  return state === "outage" ? it("outage.state") : t(`status.state.${state}`)
})
const chat = ctx.chat
const giveBack = useGiveBack()
const busy = ref(false)
const error = ref("")

const row = computed(
  () =>
    agentRows(ctx.instance.value, {
      tokenUsage: chat.tokenUsage,
      runningJobs: chat.runningJobs,
      modelByTab: chat.modelByTab,
      processing: chat.processingByTab,
      outages: chat.outageByTab,
      rootName: chat._rootSourceName,
    }).find((r) => r.name === props.name) || null,
)

const creature = computed(() => ctx.instance.value?.creatures?.find((one) => one.name === props.name))

const lifecycle = (verb) =>
  change(async () => {
    if (verb === "start") await terrariumAPI.startCreature(ctx.sessionId.value, props.name)
    else await terrariumAPI.stopCreature(ctx.sessionId.value, props.name)
    await ctx.refresh()
  })

async function rename() {
  const name = await askName(it, props.name, it("graph.quickAdd.name"))
  // The sheet is that of the former name.
  if (name) await change(async () => (await ctx.renameCreature(creature.value, name)) && ctx.backSheet())
}

const takeBack = () => change(async () => (await giveBack(ctx.sessionId.value, creature.value)) && ctx.closeSheet())

async function change(action) {
  if (busy.value) return
  busy.value = true
  error.value = ""
  try {
    await action()
  } catch (err) {
    error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    busy.value = false
  }
}

function openChat() {
  chat.openTab(row.value.key)
  ctx.setTab("chat")
  ctx.closeSheet()
}
</script>
