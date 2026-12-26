<template>
  <div class="flex flex-col gap-1.5" data-test="gem-happens">
    <span :class="LABEL">{{ t("gems.setup.happens") }}</span>
    <div class="flex flex-wrap items-center gap-2">
      <ListPopover v-for="(rule, at) in rules" :key="at" :visible="open === at" :width="340" placement="bottom-start" popper-class="kt-tap" @update:visible="show(at, $event)">
        <template #reference>
          <span class="kt-v2-card kt-v2-b border min-h-9 pl-2.5 pr-1 flex items-center gap-1">
            <button type="button" class="min-h-9 flex items-center gap-1.5 text-left kt-text-body text-warm-800 dark:text-warm-100" :aria-expanded="open === at" :title="t('gems.setup.changeHappening')" :data-test="`gem-happening-${at}`"><span class="i-carbon-mobile shrink-0 text-warm-500" aria-hidden="true" />{{ timeText(rule, t) }}</button>
            <button type="button" class="w-6 h-6 shrink-0 flex items-center justify-center rounded text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" :aria-label="t('common.remove')" :data-test="`gem-happening-remove-${at}`" @click.stop="drop(at)"><span class="i-carbon-close" /></button>
          </span>
        </template>
        <div v-if="open === at" class="flex flex-wrap items-center gap-2 p-1"><WakingTime happens :trigger="{ options: rule }" @update="change(at, $event)" /></div>
      </ListPopover>
      <button type="button" class="h-9 px-2.5 rounded-lg kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10 flex items-center gap-1.5" data-test="gem-add-happening" @click="add"><span class="i-carbon-add" />{{ t("gems.setup.addHappening") }}</button>
    </div>
    <span :class="HINT">{{ t("gems.setup.happensHint") }}</span>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import ListPopover from "@/design/menu/ListPopover.vue"
import { HINT, LABEL } from "@/design/settings/formText"
import WakingTime from "@/features/triggers/WakingTime.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { HAPPENINGS } from "@/features/triggers/happenings"
import { timeText } from "@/features/triggers/timeText"

/** What happens on a phone and wakes the Gem beside its times. */
const draft = defineModel("draft", { type: Object, required: true })
const rules = computed({ get: () => draft.value.settings.wakes_on, set: (next) => (draft.value.settings.wakes_on = next) })
const { t } = useI18n()

// The one whose fields are open.
const open = ref(-1)
const show = (at, on) => (on ? (open.value = at) : open.value === at && (open.value = -1))

const change = (at, { options }) => (rules.value = rules.value.toSpliced(at, 1, options))

function drop(at) {
  open.value = -1
  rules.value = rules.value.toSpliced(at, 1)
}

function add() {
  open.value = rules.value.length
  rules.value = [...rules.value, { what: HAPPENINGS[0] }]
}
</script>
