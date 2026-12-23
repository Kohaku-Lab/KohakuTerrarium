<template>
  <SectionShell :title="t('set.cost.title')" :hint="t('set.cost.hint')" bare>
    <div class="flex flex-col gap-6">
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div v-for="card in cards" :key="card.key" class="kt-v2-card px-4 py-3">
          <div class="text-[11px] uppercase tracking-wider text-warm-500">{{ t(card.label) }}</div>
          <div class="mt-1 font-mono text-xl" :class="card.cls">{{ formatTokens(card.value) }}</div>
        </div>
        <div class="kt-v2-card px-4 py-3" data-test="cost-total">
          <div class="text-[11px] uppercase tracking-wider text-warm-500">{{ t("set.cost.estimate") }}</div>
          <CostAmount v-if="rows.length" class="mt-1 text-lg" :cost="totals.cost" />
          <div v-else class="mt-1 font-mono text-xl text-warm-400">—</div>
        </div>
      </div>
      <SettingsGroup :title="t('set.cost.conversation')" :description="note" data-test="v2-settings-cost">
        <SettingsRow v-for="row in rows" :key="row.key" :title="row.label" :hint="ratesOf(row.model)" data-test="cost-row">
          <div class="flex flex-col items-end gap-0.5 text-xs text-right max-md:items-start max-md:text-left">
            <CostAmount :cost="row.cost" />
            <span class="flex gap-3 font-mono text-[11px] text-warm-500">
              <span>{{ t("set.cost.in") }} {{ formatTokens(row.prompt) }}</span>
              <span>{{ t("set.cost.out") }} {{ formatTokens(row.completion) }}</span>
              <span class="text-aquamarine">{{ t("set.cost.cached") }} {{ formatTokens(row.cached) }}</span>
            </span>
          </div>
        </SettingsRow>
        <div v-if="!rows.length" class="px-4 py-6 text-center text-sm text-warm-400">{{ t("set.cost.empty") }}</div>
      </SettingsGroup>
    </div>
  </SectionShell>
</template>

<script setup>
import { computed } from "vue"

import { tabLabel } from "@/features/session/model/creatureKeys"
import { formatTokens } from "@/features/session/model/settings/settingsModel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"
import SectionShell from "@/features/session/settings/SectionShell.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { noCost, sumCosts } from "@/platform/cost/cost"
import CostAmount from "@/platform/cost/CostAmount.vue"
import { useModelPrices } from "@/platform/cost/modelPrice"
import { useI18n } from "@/platform/i18n/i18n"

/** What the session used and cost: in total, for each conversation, and for the sub-agents together. */
const t = useV2T()
const { t: say } = useI18n()
const session = useSessionV2()
const chat = session.chat

function modelOf(key) {
  const live = chat.modelByTab?.[key]
  return live?.llmName || live?.model || chat.sessionInfo?.llmName || chat.sessionInfo?.model || ""
}

const conversations = computed(() =>
  Object.entries(chat.tokenUsage || {})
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

const subagents = computed(() => {
  const jobs = Object.values(chat.subagentUsageByJob || {}).filter((u) => u.total > 0)
  if (!jobs.length) return []
  const sum = (field) => jobs.reduce((n, u) => n + (u[field] || 0), 0)
  return [
    {
      key: "sub-agents",
      label: t("set.cost.subagents"),
      model: "",
      prompt: sum("prompt"),
      completion: sum("completion"),
      cached: sum("cached"),
      cost: sumCosts(jobs.map((u) => u.cost)),
    },
  ]
})
const rows = computed(() => [...conversations.value, ...subagents.value])

const priceOf = useModelPrices(() => conversations.value.map((row) => row.model))

function ratesOf(model) {
  const known = priceOf(model)
  if (!known) return model
  if (!known.price) return say("cost.noRates", { model })
  const { input, cached, output } = known.price
  return say("cost.rates", { model, input, cached: cached ?? input, output })
}

const note = computed(() => {
  const dates = conversations.value.map((row) => priceOf(row.model)?.read_on).filter(Boolean)
  return [t("set.cost.note"), dates.length ? say("cost.readOn", { date: dates.sort()[0] }) : ""].filter(Boolean).join(" ")
})

const totals = computed(() => ({ prompt: 0, completion: 0, cached: 0, cost: noCost(), ...chat.sessionTokenTotals }))
const cards = computed(() => [
  { key: "in", label: "set.cost.in", value: totals.value.prompt, cls: "text-warm-800 dark:text-warm-100" },
  { key: "out", label: "set.cost.out", value: totals.value.completion, cls: "text-warm-800 dark:text-warm-100" },
  { key: "cached", label: "set.cost.cached", value: totals.value.cached, cls: "text-aquamarine" },
])
</script>
