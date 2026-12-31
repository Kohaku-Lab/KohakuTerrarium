<template>
  <div role="group" :aria-label="t('asking.title', { name })">
    <p v-if="menu" class="m-0 pt-1 pb-1.5 kt-text-caption text-warm-600 dark:text-warm-400" :class="inset" data-test="asking-now">{{ t(nowKeys(told)[0]) }} · {{ t(nowKeys(told)[1]) }}</p>
    <button v-for="one in options" :key="one.id" type="button" :role="menu ? 'menuitemradio' : undefined" :aria-checked="menu ? one.id === chosen : undefined" :aria-pressed="menu ? undefined : one.id === chosen" class="w-full min-h-11 py-1.5 flex items-start gap-2.5 text-left hover:bg-warm-200/60 dark:hover:bg-warm-800 disabled:opacity-60" :class="[inset, menu && 'rounded-md']" :disabled="busy" :data-test="`asking-${one.id}`" @click="$emit('choose', one.id)">
      <span class="mt-0.75 shrink-0 text-warm-500" :class="one.icon" aria-hidden="true" />
      <span class="flex-1 min-w-0">
        <span class="block kt-text-body" :class="one.id === chosen ? 'font-medium text-iolite dark:text-iolite-light' : 'text-warm-800 dark:text-warm-100'">{{ t(`asking.${one.id}`) }}</span>
        <span v-if="one.hint" class="block kt-text-caption text-warm-600 dark:text-warm-400">{{ t(one.hint) }}</span>
      </span>
      <span v-if="one.id === chosen" class="i-carbon-checkmark mt-0.75 shrink-0 text-iolite dark:text-iolite-light" aria-hidden="true" />
    </button>
    <button v-if="mayOpen" type="button" :role="menu ? 'menuitem' : undefined" class="w-full min-h-11 py-1.5 flex items-center gap-2.5 text-left kt-text-caption text-iolite dark:text-iolite-light hover:bg-warm-200/60 dark:hover:bg-warm-800" :class="[inset, menu && 'rounded-md']" data-test="asking-open-settings" @click="lead">
      <span class="w-4 shrink-0" aria-hidden="true" />
      <span class="flex-1 min-w-0">{{ t(said) }}</span>
      <span class="i-carbon-chevron-right shrink-0" aria-hidden="true" />
    </button>
    <p v-if="error" class="m-0 py-1.5 kt-text-caption text-coral-shadow dark:text-coral-light break-words" :class="inset" role="alert" data-test="asking-error">{{ t("asking.failed", { error }) }}</p>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { chosenOf, nowKeys, useAskingSettings } from "@/features/session/model/useAsking"
import { useV2T } from "@/platform/i18n/sessionTexts"

/** Whether the creature `name` asks before it changes something: the three choices, and the way to what Settings say. Emits `left` when that is taken. `menu`: the rows are those of a menu, below what holds now and whose choice that is. */
const props = defineProps({
  name: { type: String, required: true },
  told: { type: Object, required: true },
  busy: { type: Boolean, default: false },
  error: { type: String, default: "" },
  menu: { type: Boolean, default: false },
})
const emit = defineEmits(["choose", "left"])

const t = useV2T()
const inset = computed(() => (props.menu ? "px-2" : "px-4"))
const chosen = computed(() => chosenOf(props.told))
const { mayOpen, open } = useAskingSettings()
const said = computed(() => (props.told.settings ? "asking.settingsAsk" : "asking.settingsFree"))
function lead() {
  emit("left")
  open()
}
const options = computed(() => [
  { id: "ask", icon: "i-carbon-chat", hint: "asking.askHint" },
  { id: "free", icon: "i-carbon-play-outline", hint: "asking.freeHint" },
  { id: "settings", icon: "i-carbon-settings", hint: mayOpen.value ? "" : said.value },
])
</script>
