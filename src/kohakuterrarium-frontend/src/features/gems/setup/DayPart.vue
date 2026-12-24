<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-col gap-1.5" role="radiogroup" :aria-label="t('gems.setup.rhythm')">
      <span :class="LABEL">{{ t("gems.setup.rhythm") }}</span>
      <ChoiceRow v-for="kind in RHYTHMS" :key="kind" :picked="draft.settings.rhythm === kind" :title="t(`gems.rhythm.${kind}`)" :aside="price(kind)" :data-test="`gem-rhythm-${kind}`" @pick="pick(kind)">
        <span class="block mt-0.5" :class="HINT">{{ t(`gems.rhythm.${kind}About`) }}</span>
        <DayLine class="mt-2" :rhythm="kind" :fixed="timesOf(kind)" />
      </ChoiceRow>
      <span class="flex flex-wrap items-center gap-x-4 gap-y-1" :class="HINT">
        <span class="flex items-center gap-1.5"><span class="w-2 h-2 rounded-full border-2 border-solid border-amber" />{{ t("gems.setup.dotFixed") }}</span>
        <span class="flex items-center gap-1.5"><span class="w-2 h-2 rounded-full bg-aquamarine" />{{ t("gems.setup.dotOwn") }}</span>
      </span>
      <span :class="HINT">{{ hint }}</span>
    </div>
    <div class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.times") }}</span>
      <div class="flex flex-wrap items-center gap-2">
        <span v-for="(time, at) in times" :key="at" class="kt-v2-card kt-v2-b border h-9 pl-2 pr-1 flex items-center gap-0.5">
          <input type="time" class="dark:[color-scheme:dark] bg-transparent border-none outline-none font-mono kt-text-body text-warm-800 dark:text-warm-100" :value="time" :aria-label="t('gems.setup.time')" @change="setTime(at, $event.target.value)" />
          <button v-if="times.length > 1" type="button" class="w-6 h-6 flex items-center justify-center rounded text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" :aria-label="t('common.remove')" @click="dropTime(at)"><span class="i-carbon-close" /></button>
        </span>
        <button type="button" class="h-9 px-2.5 rounded-lg kt-text-body text-iolite hover:bg-iolite/10 flex items-center gap-1.5" data-test="gem-add-time" @click="addTime"><span class="i-carbon-add" />{{ t("gems.setup.addTime") }}</button>
      </div>
      <span :class="HINT">{{ t("gems.setup.timesHint") }}</span>
      <span v-if="clock" class="flex flex-wrap items-center gap-x-2" :class="HINT" data-test="gem-other-clock"
        >{{ t("gems.setup.otherClock", { time: clock }) }}<button type="button" :class="LINK" data-test="gem-use-clock" @click="draft.settings.timezone = zoneHere()">{{ t("gems.setup.useClock") }}</button></span
      >
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { otherClock, zoneHere } from "@/features/gems/model/clock"
import { RHYTHMS, WAKES, costOf, roughly } from "@/features/gems/model/rhythm"
import ChoiceRow from "@/features/gems/setup/ChoiceRow.vue"
import DayLine from "@/features/gems/setup/DayLine.vue"
import { HINT, LABEL, LINK } from "@/features/gems/setup/words"
import { useModelNames } from "@/features/models/inventory/useModelNames"
import { useModelPrices } from "@/platform/cost/modelPrice"
import { useI18n } from "@/platform/i18n/i18n"

/** How the Gem spends its day: the rhythm, what that costs about, and the times that are fixed. */
const props = defineProps({
  // Rhythm → the times it has of its own.
  slots: { type: Object, required: true },
  standard: { type: String, default: "" },
  // How far the clock of a Gems that lives is ahead of UTC, in minutes.
  offset: { type: Number, default: null },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()
const nameOfModel = useModelNames()

const model = computed(() => draft.value.model || props.standard)
const priceOf = useModelPrices(() => [model.value])
const known = computed(() => priceOf(model.value))
const hint = computed(() => {
  if (model.value && !known.value) return ""
  if (!known.value?.price) return t("gems.setup.costUnknown")
  return t(known.value.subscription ? "gems.setup.costSubscription" : "gems.setup.costHint", { model: nameOfModel(model.value) })
})
const clock = computed(() => (props.offset === null || draft.value.settings.timezone === zoneHere() ? "" : otherClock(props.offset)))
const own = (kind) => props.slots[kind] || ["09:00", "21:00"]
const timesOf = (kind) => (kind === draft.value.settings.rhythm && draft.value.settings.slots.length ? draft.value.settings.slots : own(kind))
const times = computed(() => timesOf(draft.value.settings.rhythm))

function price(kind) {
  const cost = costOf(kind, known.value?.price)
  return cost !== null ? t("gems.setup.aDay", { usd: roughly(cost) }) : t("gems.setup.wakes", { n: WAKES[kind] })
}

function setSlots(next) {
  const sorted = [...new Set(next.filter(Boolean))].sort()
  const usual = own(draft.value.settings.rhythm)
  draft.value.settings.slots = sorted.join() === usual.join() ? [] : sorted
}

function pick(kind) {
  draft.value.settings.rhythm = kind
  draft.value.settings.slots = []
}

const setTime = (at, value) => setSlots(times.value.map((time, i) => (i === at ? value : time)))
const dropTime = (at) => setSlots(times.value.filter((_, i) => i !== at))
/** The first full hour from noon on that is not taken. */
function addTime() {
  const hours = Array.from({ length: 24 }, (_, i) => `${String((12 + i) % 24).padStart(2, "0")}:00`)
  setSlots([...times.value, hours.find((hour) => !times.value.includes(hour))])
}
</script>
