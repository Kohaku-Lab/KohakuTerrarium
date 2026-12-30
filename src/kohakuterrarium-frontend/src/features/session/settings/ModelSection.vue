<template>
  <SectionShell :title="t('set.model.title')" :hint="isCompact ? t('phone.modelHint') : t('set.model.hint')" :error="unread" :status="status" bare>
    <SettingsGroup v-if="isCompact" data-test="v2-settings-models">
      <button v-for="row in rows" :key="row.name" type="button" class="w-full min-h-14 flex items-center gap-3 px-4 py-2 text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`v2-settings-model-${row.name}`" @click="session.openSheet('model', { agent: row.name })">
        <span class="flex-1 min-w-0">
          <span class="block truncate kt-text-emphasis font-medium text-warm-800 dark:text-warm-100">{{ row.name }}</span>
          <span class="flex items-center gap-2 min-w-0 kt-text-caption">
            <span class="truncate font-mono text-iolite dark:text-iolite-light">{{ row.current || "—" }}</span>
            <span v-if="row.context" class="shrink-0 font-mono text-warm-500">{{ formatTokens(row.context) }}</span>
          </span>
        </span>
        <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
      </button>
    </SettingsGroup>
    <SettingsGroup v-else data-test="v2-settings-models">
      <SettingsRow v-for="row in rows" :key="row.name" :title="row.name" :hint="rowHint(row)" :status="rowErrors[row.name] || ''" tone="error">
        <span v-if="row.guest" class="kt-text-body text-warm-500">{{ it("guests.mark") }}</span>
        <ModelPill v-else :selector="drafts[row.name]" :models="models" :empty="t('set.model.pick')" :whose="row.name" :open="panel.isOpen(row.name)" :disabled="saving || row.away" wraps :data-test="`v2-settings-pick-${row.name}`" @click="panel.show(row.name)" />
      </SettingsRow>
    </SettingsGroup>
    <ModelPick v-if="chosen" v-model:open="panel.open.value" bare context :value="drafts[chosen.name]" :save="keepDraft" :creature="chosen.runs" :length="chosen.length" />
    <template v-if="!isCompact" #actions>
      <span class="flex-1 kt-text-caption text-warm-400">{{ changed.length ? t("set.pending", { n: changed.length }) : "" }}</span>
      <button class="h-8 px-3 rounded-md kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-40" :disabled="!changed.length || saving" @click="resetDrafts">{{ t("set.reset") }}</button>
      <button class="h-8 px-4 rounded-md kt-text-body bg-iolite text-white disabled:opacity-40" :disabled="!changed.length || saving" data-test="v2-settings-models-apply" @click="apply">{{ saving ? t("set.saving") : t("set.apply") }}</button>
    </template>
  </SectionShell>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue"

import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { creatureNames, errorText, formatTokens } from "@/features/session/settings/settingsModel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useI18n } from "@/platform/i18n/i18n"
import { useV2T } from "@/platform/i18n/sessionTexts"
import SectionShell from "@/design/settings/SectionShell.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { useDensity } from "@/platform/device/useDensity"
import ModelPick from "@/features/models/choice/ModelPick.vue"
import { accessOf } from "@/features/models/inventory/modelAccess"
import { useSavedModels } from "@/features/models/inventory/useModelInventory"
import ModelPill from "@/features/models/named/ModelPill.vue"
import { usePanelOfRows } from "@/features/models/switcher/usePanelOfRows"
import { contextOfCreature, modelOfCreature } from "@/features/session/model/phone/phoneModel"
import { creatureStatus } from "@/state/sessions/members/creatures"
import { terrariumAPI } from "@/platform/api/api"
import { useWhileShown } from "@/platform/time/useWhileShown"

/** Every creature's model with its options in one table; picks are applied together. On phones a creature's row opens the model sheet, which switches it at once. */
const t = useV2T()
const { t: it } = useI18n()
const session = useSessionV2()
const { isCompact } = useDensity()
const chat = session.chat

const { models, error: unread, revalidateIfStale } = useSavedModels()
useWhileShown(revalidateIfStale)
const saving = ref(false)
const status = ref("")
const drafts = reactive({})
const rowErrors = reactive({})

function creatureByName(name) {
  return (session.instance.value?.creatures || []).find((c) => c.name === name) || null
}

function recordModel(name, canonical) {
  for (const key of new Set([name, tabKeyFor(name, chat._rootSourceName)])) {
    chat.modelByTab[key] = { ...(chat.modelByTab[key] || {}), model: canonical, llmName: canonical }
  }
}

const rows = computed(() =>
  creatureNames(session.instance.value).map((name) => {
    const c = creatureByName(name)
    const live = contextOfCreature(session.instance.value, chat, name)
    return { name, current: modelOfCreature(session.instance.value, chat, name), live, context: live.limit || session.instance.value?.context_limit || session.instance.value?.max_context || 0, guest: !!c?.guest, away: creatureStatus(c) === "away" }
  }),
)

// One panel for all rows, there from the first time that it is asked for.
const panel = usePanelOfRows()
const chosen = computed(() => {
  const row = rows.value.find((r) => r.name === panel.of.value)
  return row && { name: row.name, runs: { access: accessOf(creatureByName(row.name)), live: drafts[row.name] === row.current ? { ...row.live, maxContext: row.live.limit } : null }, length: row.live.length }
})
const keepDraft = (selector) => (drafts[panel.of.value] = selector)

const rowHint = (row) => (row.context ? it("common.fact", { label: t("set.model.context"), value: formatTokens(row.context) }) : "")
const changed = computed(() => rows.value.filter((r) => drafts[r.name] && drafts[r.name] !== r.current))

function resetDrafts() {
  for (const r of rows.value) drafts[r.name] = r.current
  for (const k of Object.keys(rowErrors)) delete rowErrors[k]
  status.value = ""
}

async function apply() {
  const sid = session.sessionId.value
  if (!sid) return
  saving.value = true
  status.value = ""
  let ok = 0
  for (const row of changed.value) {
    delete rowErrors[row.name]
    try {
      const res = await terrariumAPI.switchCreatureModel(sid, row.name, drafts[row.name])
      const canonical = res?.model || drafts[row.name]
      recordModel(row.name, canonical)
      drafts[row.name] = canonical
      baseline[row.name] = canonical
      ok += 1
    } catch (err) {
      rowErrors[row.name] = errorText(err)
    }
  }
  try {
    await session.refresh()
  } finally {
    if (ok) status.value = t("set.model.switched", { n: ok })
    saving.value = false
  }
}

// A row the user has not edited follows the live model; an edited row keeps the pick.
const baseline = {}
watch(
  () => rows.value.map((r) => `${r.name}=${r.current}`).join("|"),
  () => {
    for (const r of rows.value) {
      if (drafts[r.name] === undefined || drafts[r.name] === baseline[r.name]) drafts[r.name] = r.current
      baseline[r.name] = r.current
    }
  },
  { immediate: true },
)
</script>
