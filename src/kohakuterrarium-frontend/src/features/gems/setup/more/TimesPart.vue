<template>
  <div class="flex flex-col gap-1.5">
    <span :class="LABEL">{{ t("gems.setup.times") }}</span>
    <div class="flex flex-wrap items-center gap-2">
      <span v-for="(time, at) in times" :key="at" class="kt-v2-card kt-v2-b border h-9 pl-2 pr-1 flex items-center gap-0.5">
        <input type="time" class="dark:[color-scheme:dark] bg-transparent border-none outline-none font-mono kt-text-body text-warm-800 dark:text-warm-100" :value="time" :aria-label="t('gems.setup.time')" @change="setTime(at, $event.target.value)" />
        <button v-if="times.length > 1" type="button" class="w-6 h-6 flex items-center justify-center rounded text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" :aria-label="t('common.remove')" @click="dropTime(at)"><span class="i-carbon-close" /></button>
      </span>
      <button type="button" class="h-9 px-2.5 rounded-lg kt-text-body text-iolite hover:bg-iolite/10 flex items-center gap-1.5" data-test="gem-add-time" @click="addTime"><span class="i-carbon-add" />{{ t("gems.setup.addTime") }}</button>
      <HappeningChips v-model="draft.settings.wakes_on" />
    </div>
    <span :class="HINT">{{ t("gems.setup.timesHint") }}</span>
    <span v-if="clock" class="flex flex-wrap items-center gap-x-2" :class="HINT" data-test="gem-other-clock"
      >{{ t("gems.setup.otherClock", { time: clock }) }}<button type="button" :class="LINK" data-test="gem-use-clock" @click="draft.settings.timezone = zoneHere()">{{ t("gems.setup.useClock") }}</button></span
    >
  </div>
</template>

<script setup>
import { computed } from "vue"

import HappeningChips from "@/features/gems/setup/more/HappeningChips.vue"
import { otherClock, zoneHere } from "@/state/gems/clock"
import { ownTimes, timesOf } from "@/features/gems/model/rhythm"
import { HINT, LABEL, LINK } from "@/design/settings/formText"
import { useI18n } from "@/platform/i18n/i18n"

/** The times at which the Gem wakes in any case, what else wakes it on a phone, and the clock they go by. */
const props = defineProps({
  // Rhythm → the times it has of its own.
  slots: { type: Object, required: true },
  // How far its clock is ahead of UTC, in minutes.
  offset: { type: Number, default: null },
})
const draft = defineModel("draft", { type: Object, required: true })
const { t } = useI18n()

const clock = computed(() => (props.offset === null || draft.value.settings.timezone === zoneHere() ? "" : otherClock(props.offset)))
const times = computed(() => timesOf(draft.value.settings, props.slots))

function setSlots(next) {
  const sorted = [...new Set(next.filter(Boolean))].sort()
  const usual = ownTimes(props.slots, draft.value.settings.rhythm)
  draft.value.settings.slots = sorted.join() === usual.join() ? [] : sorted
}

const setTime = (at, value) => setSlots(times.value.map((time, i) => (i === at ? value : time)))
const dropTime = (at) => setSlots(times.value.filter((_, i) => i !== at))
/** The first full hour from noon on that is not taken. */
function addTime() {
  const hours = Array.from({ length: 24 }, (_, i) => `${String((12 + i) % 24).padStart(2, "0")}:00`)
  setSlots([...times.value, hours.find((hour) => !times.value.includes(hour))])
}
</script>
