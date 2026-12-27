<template>
  <div class="h-full min-h-0 overflow-y-auto py-1" data-test="v2-widget-agents">
    <div v-if="error" class="px-3 py-1 kt-text-caption text-coral">{{ error }}</div>
    <div v-if="!creatures.length" class="px-3 py-6 text-center kt-text-caption text-warm-400">{{ rosterPending(ctx.instance.value) ? it("common.loading") : t("widget.agents.empty") }}</div>
    <div v-for="c in creatures" :key="c.creature_id || c.name" v-bind="order.row(orderIdOf(c))" class="group relative flex items-center gap-2.5 px-3 py-2 hover:bg-warm-200/60 dark:hover:bg-warm-800/60" :class="[ctx.chat.activeTab === keyOf(c) ? 'bg-iolite/5' : '', order.dragged.value === orderIdOf(c) ? 'opacity-50' : '']">
      <DropLine :side="order.line(orderIdOf(c))" />
      <span class="w-3.5 shrink-0 flex justify-center kt-text-body"><CreatureMark :state="creatureState(creatureStatus(c), creatureWork(ctx.chat, keyOf(c)))" /></span>
      <div class="min-w-0 flex-1">
        <div class="flex items-center gap-1.5 kt-text-body min-w-0" :class="creatureStatus(c) === 'away' ? 'text-warm-500' : 'text-warm-800 dark:text-warm-100'">
          <InlineName class="truncate font-medium" :value="c.name" :disabled="!ctx.canRenameCreature(c)" :rename="(name) => ctx.renameCreature(c, name)" />
          <span v-if="isPrivileged(c)" class="i-carbon-security text-iolite kt-text-body shrink-0" :title="t('privileged')" />
          <GuestMark v-if="c.guest" class="kt-text-caption" />
          <SiteChip v-if="mode === 'side'" :node-id="c.files_node || c.home_node || '_host'" />
        </div>
        <ReturnFailed v-if="c.notBack" :failed="c.notBack" @done="ctx.refresh()">
          <div class="kt-text-caption text-warm-500">{{ absentLine(c) }}</div>
        </ReturnFailed>
        <div v-else-if="creatureStatus(c) === 'away'" class="kt-text-caption text-warm-500 truncate" :title="absentLine(c)">{{ absentLine(c) }}</div>
        <div v-else class="kt-text-caption text-warm-500 truncate font-mono" :title="creatureModel(c)">{{ c.guest ? it("guests.mark") : nameOfModel(creatureModel(c)) || t("widget.noModel") }}</div>
      </div>
      <button class="h-6 max-md:h-10 px-2 max-md:px-3 rounded kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10 shrink-0" aria-keyshortcuts="Alt+ArrowUp Alt+ArrowDown" :data-test="`v2-agent-chat-${c.name}`" :aria-label="`${t('widget.openChat')}: ${c.name}`" @click="openChat(c)">{{ t("widget.openChat") }}</button>
      <button v-if="offeredAction(c, creatureStatus(c)) === 'stop'" class="h-6 max-md:h-10 px-2 max-md:px-3 rounded kt-text-body text-coral hover:bg-coral/10 shrink-0 disabled:opacity-40" :disabled="!!pending[c.name]" :aria-label="`${t('widget.stop')}: ${c.name}`" @click="lifecycle(c, 'stop')">{{ t("widget.stop") }}</button>
      <button v-else-if="offeredAction(c, creatureStatus(c)) === 'start'" class="h-6 max-md:h-10 px-2 max-md:px-3 rounded kt-text-body text-aquamarine-shadow dark:text-aquamarine-light hover:bg-aquamarine/10 shrink-0 disabled:opacity-40" :disabled="!!pending[c.name]" :aria-label="`${t('widget.start')}: ${c.name}`" @click="lifecycle(c, 'start')">{{ t("widget.start") }}</button>
    </div>
    <span class="sr-only" role="status">{{ order.said.value }}</span>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from "vue"

import SiteChip from "@/features/cluster/SiteChip.vue"
import { offeredAction } from "@/state/machines/absent"
import ReturnFailed from "@/features/cluster/away/ReturnFailed.vue"
import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { useWaitingToast } from "@/features/cluster/away/useWaitingToast"
import CreatureMark from "@/design/marks/CreatureMark.vue"
import DropLine from "@/design/marks/DropLine.vue"
import GuestMark from "@/design/marks/GuestMark.vue"
import InlineName from "@/design/InlineName.vue"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { creatureState, creatureStatus, creatureWork, isPrivileged, listedCreatures, orderIdOf, rosterPending } from "@/state/sessions/members/creatures"
import { useOwnOrder } from "@/features/session/model/useOwnOrder"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { creatureModel } from "@/features/session/model/widgets/widgetData"
import { terrariumAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** The session's creatures: status, model, busy state; open a creature's chat, start / stop it, or drag it to its place. */
defineProps({ mode: { type: String, default: "widget" } })

const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()
const sayWhatWaits = useWaitingToast()
const nameOfModel = useModelNames()
const { absentLine } = useMachineTexts()
const pending = reactive({})
const error = ref("")

const creatures = computed(() => listedCreatures(ctx.instance.value))
const order = useOwnOrder(ctx, "creatures", () => creatures.value.map((c) => ({ id: orderIdOf(c), name: c.name })))

const keyOf = (c) => tabKeyFor(c.name, ctx.chat._rootSourceName)

function openChat(c) {
  ctx.chat.openTab(keyOf(c))
  ctx.setTab("chat")
  ctx.closeWidget()
}

async function lifecycle(c, verb) {
  const sid = ctx.sessionId.value
  if (!sid || pending[c.name]) return
  pending[c.name] = true
  error.value = ""
  try {
    if (verb === "start") await terrariumAPI.startCreature(sid, c.name)
    else sayWhatWaits((await terrariumAPI.stopCreature(sid, c.name))?.waiting, "machine.stoppedLater")
    await ctx.refresh()
  } catch (err) {
    error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    pending[c.name] = false
  }
}
</script>
