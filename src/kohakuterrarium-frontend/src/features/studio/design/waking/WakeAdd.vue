<template>
  <ListPopover v-model:visible="open" :width="300" placement="bottom-end" popper-class="kt-tap">
    <template #reference>
      <button type="button" class="st-plus" :title="t('design.wakes.add')" :aria-label="t('design.wakes.add')" :aria-expanded="open" data-control="studio.wakes" data-test="design-wake-add"><span class="i-carbon-add" /></button>
    </template>
    <div class="flex flex-col">
      <button v-for="one in ways" :key="one.id" type="button" :class="ROW" :data-test="`design-wake-add-${one.id}`" @click="choose(one)"><span :class="one.icon" class="shrink-0 text-warm-500" />{{ one.label }}</button>
      <div class="kt-v2-line border-t my-1" />
      <p class="m-0 px-2 py-1 kt-text-caption text-warm-500">{{ t("raise.wakes.canSet") }}</p>
      <button v-for="one in wakers" :key="one.name" type="button" :class="ROW" role="switch" :aria-checked="one.on" :disabled="one.fixed" :data-test="`design-waker-${one.name}`" @click="creature.toggleModule('trigger', one.name, one.extra)"><span class="shrink-0" :class="one.on ? 'i-carbon-checkbox-checked text-iolite dark:text-iolite-light' : 'i-carbon-checkbox text-warm-500'" />{{ one.label }}</button>
    </div>
  </ListPopover>
</template>

<script setup>
import { computed, ref } from "vue"

import ListPopover from "@/design/menu/ListPopover.vue"
import { entryOf } from "@/features/studio/design/shelf/entryOf"
import { useDesign } from "@/features/studio/design/useDesign"
import { FIRST } from "@/features/triggers/schedule"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useI18n } from "@/platform/i18n/i18n"

/** One more thing that wakes the creature: a time, something that happens, what the keeper is told, or a time it sets for itself. */
const emit = defineEmits(["add"])

const ROW = "w-full min-h-9 px-2 py-1.5 rounded-lg flex items-center gap-2 text-left kt-text-body text-warm-800 dark:text-warm-100 hover:bg-iolite/10 disabled:opacity-60"

const { t } = useI18n()
const { creature, effective, tell } = useDesign()
const catalog = useStudioCatalogStore()
const open = ref(false)

const ways = computed(() => [
  { id: "schedule", icon: "i-carbon-time", label: t("raise.at.add"), trigger: { type: "schedule", options: { daily_at: FIRST.daily_at }, prompt: "" } },
  { id: "timer", icon: "i-carbon-renew", label: t("raise.wakes.addTimer"), trigger: { type: "timer", options: { interval: 3600 }, prompt: "" } },
  { id: "happening", icon: "i-carbon-mobile", label: t("raise.on.add"), trigger: { type: "happening", options: { what: "charging" }, prompt: "" } },
  { id: "tell", icon: "i-carbon-chat", label: t("design.wakes.ask") },
])
function choose({ trigger }) {
  open.value = false
  if (trigger) emit("add", trigger)
  else tell(t("design.wakes.tell"))
}

const LABELS = { add_timer: "raise.wakes.setsTimer", add_schedule: "raise.wakes.setsSchedule", add_happening: "raise.wakes.setsHappening", watch_channel: "raise.wakes.watches" }
const wakers = computed(() =>
  catalog.triggers.map((one) => {
    const on = (effective.value?.wakers || []).includes(one.name)
    return { name: one.name, on, fixed: on && !creature.isWired("trigger", one.name), label: LABELS[one.name] ? t(LABELS[one.name]) : one.name, extra: entryOf(one) }
  }),
)
</script>
