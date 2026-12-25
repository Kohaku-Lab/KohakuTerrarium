<template>
  <div role="group" :aria-label="t('asking.title', { name })">
    <p class="m-0 pt-1 pb-1.5 kt-text-caption text-warm-600 dark:text-warm-400" :class="inset" data-test="asking-now">{{ t(told.asks ? "asking.first" : "asking.ahead") }} · {{ t(WHOSE[told.whose]) }}</p>
    <button v-for="one in options" :key="one.id" type="button" :role="menu ? 'menuitemradio' : undefined" :aria-checked="menu ? one.id === chosen : undefined" :aria-pressed="menu ? undefined : one.id === chosen" class="w-full min-h-11 py-1.5 flex items-start gap-2.5 text-left hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-60" :class="[inset, menu && 'rounded-md']" :disabled="busy" :data-test="`asking-${one.id}`" @click="$emit('choose', one.id)">
      <span class="mt-0.75 shrink-0 text-warm-500" :class="one.icon" aria-hidden="true" />
      <span class="flex-1 min-w-0">
        <span class="block kt-text-body" :class="one.id === chosen ? 'font-medium text-iolite dark:text-iolite-light' : 'text-warm-800 dark:text-warm-100'">{{ t(`asking.${one.id}`) }}</span>
        <span class="block kt-text-caption text-warm-600 dark:text-warm-400">{{ t(one.hint) }}</span>
      </span>
      <span v-if="one.id === chosen" class="i-carbon-checkmark mt-0.75 shrink-0 text-iolite dark:text-iolite-light" aria-hidden="true" />
    </button>
    <p v-if="error" class="m-0 py-1.5 kt-text-caption text-coral-shadow dark:text-coral-light break-words" :class="inset" role="alert" data-test="asking-error">{{ t("asking.failed", { error }) }}</p>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { chosenOf } from "@/features/session/model/asking/useAsking"
import { useV2T } from "@/features/session/model/v2Strings"

/** Whether the creature `name` asks before it changes something: what holds now, whose choice that is, and the three choices. `menu`: the rows are those of a menu. */
const props = defineProps({
  name: { type: String, required: true },
  told: { type: Object, required: true },
  busy: { type: Boolean, default: false },
  error: { type: String, default: "" },
  menu: { type: Boolean, default: false },
})
defineEmits(["choose"])

const WHOSE = { here: "asking.whoseHere", settings: "asking.whoseSettings", start: "asking.whoseStart" }

const t = useV2T()
const inset = computed(() => (props.menu ? "px-2" : "px-4"))
const chosen = computed(() => chosenOf(props.told))
const options = computed(() => [
  { id: "ask", icon: "i-carbon-chat", hint: "asking.askHint" },
  { id: "free", icon: "i-carbon-play-outline", hint: "asking.freeHint" },
  { id: "settings", icon: "i-carbon-settings", hint: props.told.settings ? "asking.settingsAsk" : "asking.settingsFree" },
])
</script>
