<template>
  <SectionShell :title="t('set.cost.title')" :hint="t('set.cost.hint')" bare>
    <div class="flex flex-col gap-6">
      <div class="grid grid-cols-4 narrow:grid-cols-2 gap-3">
        <div v-for="card in cards" :key="card.key" class="kt-v2-card px-4 py-3">
          <div class="kt-text-micro uppercase tracking-wider text-warm-500">{{ t(card.label) }}</div>
          <div class="mt-1 font-mono kt-text-h2" :class="card.cls">{{ formatTokens(card.value) }}</div>
        </div>
        <div class="kt-v2-card px-4 py-3" data-test="cost-total">
          <div class="kt-text-micro uppercase tracking-wider text-warm-500">{{ t("set.cost.estimate") }}</div>
          <CostAmount v-if="rows.length" class="mt-1 kt-text-h2" :cost="totals.cost" />
          <div v-else class="mt-1 font-mono kt-text-h2 text-warm-400">—</div>
        </div>
      </div>
      <SettingsGroup :title="t('set.cost.conversation')" :description="note" data-test="v2-settings-cost">
        <SettingsRow v-for="row in rows" :key="row.key" :title="row.label" :hint="ratesOf(row.model)" at-end data-test="cost-row">
          <div class="flex flex-col items-end gap-0.5 kt-text-caption text-right max-md:items-start max-md:text-left">
            <CostAmount :cost="row.cost" />
            <span v-if="row.prompt || row.completion" class="kt-text-caption tabular-nums text-warm-500">{{ tokenWords({ in: row.prompt, cached: row.cached, out: row.completion }) }}</span>
          </div>
        </SettingsRow>
        <div v-if="!rows.length" class="px-4 py-6 text-center kt-text-body text-warm-400">{{ t("set.cost.empty") }}</div>
      </SettingsGroup>
    </div>
  </SectionShell>
</template>

<script setup>
import { computed } from "vue"

import { tabLabel } from "@/state/sessions/members/creatureKeys"
import { formatTokens } from "@/features/session/settings/settingsModel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useUsage } from "@/features/session/model/status/useUsage"
import { useV2T } from "@/platform/i18n/sessionTexts"
import SectionShell from "@/design/settings/SectionShell.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { noCost } from "@/platform/cost/cost"
import CostAmount from "@/platform/cost/CostAmount.vue"
import { useModelPrices } from "@/platform/cost/modelPrice"
import { useTokenWords } from "@/platform/cost/tokenWords"
import { useI18n } from "@/platform/i18n/i18n"
import { sentences } from "@/platform/i18n/sentences"

/** What the session used and cost: in total, for each conversation, and for the sub-agents and the side conversations together. */
const t = useV2T()
const { t: say } = useI18n()
const session = useSessionV2()
const chat = session.chat

function modelOf(key) {
  const live = chat.modelByTab?.[key]
  return live?.llmName || live?.model || chat.sessionInfo?.llmName || chat.sessionInfo?.model || ""
}

const conversations = computed(() =>
  Object.entries(chat.presentUsage || chat.tokenUsage || {})
    .filter(([, u]) => (u?.total || u?.prompt || u?.completion) > 0)
    .map(([key, u]) => ({
      key,
      label: tabLabel(key, chat._rootSourceName),
      model: modelOf(key),
      prompt: u.prompt || 0,
      completion: u.completion || 0,
      cached: u.cached || 0,
      cost: u.cost || noCost(),
    })),
)

const tokenWords = useTokenWords()
const { totals, left, helpers } = useUsage(session)
const gone = computed(() => left.value.filter((one) => one.total).map((one) => ({ ...one, key: `left:${one.name}`, label: t("widget.usage.left", { name: one.name }), model: "" })))
const beside = computed(() => helpers.value.map((one) => ({ ...one, key: `helpers:${one.key}`, label: t(`set.cost.${one.key}`), model: "" })))
const rows = computed(() => [...conversations.value, ...gone.value, ...beside.value])

const priceOf = useModelPrices(() => conversations.value.map((row) => row.model))

function ratesOf(model) {
  const known = priceOf(model)
  if (!known) return model
  if (!known.price) return say("cost.noRates", { model })
  const { input, cached, output } = known.price
  const named = known.own ? say("cost.ownRates", { model }) : model
  return say("cost.rates", { model: named, input, cached: cached ?? input, output })
}

const note = computed(() => {
  const dates = conversations.value.map((row) => priceOf(row.model)?.read_on).filter(Boolean)
  return sentences(t("set.cost.note"), dates.length && say("cost.readOn", { date: dates.sort()[0] }))
})

const cards = computed(() => [
  { key: "in", label: "set.cost.in", value: totals.value.prompt, cls: "text-warm-800 dark:text-warm-100" },
  { key: "out", label: "set.cost.out", value: totals.value.completion, cls: "text-warm-800 dark:text-warm-100" },
  { key: "cached", label: "set.cost.cached", value: totals.value.cached, cls: "text-aquamarine" },
])
</script>
