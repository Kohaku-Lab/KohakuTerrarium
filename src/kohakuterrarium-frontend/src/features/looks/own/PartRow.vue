<template>
  <li class="flex items-start gap-3 py-2" :data-test="`look-part-${part}`">
    <span class="w-9 h-9 mt-0.5 shrink-0 rounded-lg flex items-center justify-center" :class="state === 'good' ? 'bg-iolite/12 text-iolite dark:text-iolite-light' : state === 'bad' ? 'bg-coral/12 text-coral-shadow dark:text-coral-light' : 'bg-warm-300/40 dark:bg-warm-700/40 text-warm-600 dark:text-warm-400'"><span class="kt-text-emphasis" :class="reading ? 'i-carbon-renew animate-spin' : ICONS[state]" /></span>
    <div class="flex-1 min-w-0">
      <p class="m-0 flex flex-wrap items-baseline gap-x-2 kt-text-body text-warm-800 dark:text-warm-100">
        <span class="font-medium">{{ t(`gems.look.part.${part}`) }}</span>
        <span v-if="needed" class="kt-text-caption text-warm-600 dark:text-warm-400">{{ t("gems.look.needed") }}</span>
      </p>
      <p v-if="one?.fault" class="m-0 kt-text-caption text-coral-shadow dark:text-coral-light break-words" role="alert" :data-test="`look-fault-${part}`">{{ one.file }}: {{ faultText(t, one.fault) }}</p>
      <template v-else-if="one">
        <p class="m-0 kt-text-caption text-warm-600 dark:text-warm-400 truncate">{{ one.file }}</p>
        <p v-for="note in one.notes" :key="note" class="m-0 kt-text-caption text-amber-shadow dark:text-amber-light" :data-test="`look-note-${part}`">{{ t(`gems.look.note.${note}`) }}</p>
      </template>
      <p v-else class="m-0 kt-text-caption text-warm-600 dark:text-warm-400">{{ t(`gems.look.about.${part}`) }}</p>
    </div>
    <KButton v-if="one" variant="ghost" icon="i-carbon-close" class="kt-tap-around" :disabled="busy" :aria-label="t('gems.look.takeOut', { part: t(`gems.look.part.${part}`) })" :title="t('gems.look.takeOut', { part: t(`gems.look.part.${part}`) })" :data-test="`look-drop-${part}`" @click="$emit('drop')" />
    <KButton class="kt-tap-around" :disabled="busy" :aria-label="`${t(one ? 'gems.look.change' : 'gems.look.choose')}: ${t(`gems.look.part.${part}`)}`" @click="input.click()">{{ t(one ? "gems.look.change" : "gems.look.choose") }}</KButton>
    <input ref="input" type="file" class="hidden" accept=".png,.apng,.webp,.gif,image/png,image/webp,image/gif" :data-test="`look-file-${part}`" @change="chosen" />
  </li>
</template>

<script setup>
import { computed, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import { faultText } from "@/features/looks/own/faultText"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/gemsTexts"

/** One picture of a look in the making: what it is for, the file chosen, and what is wrong with it. */
const props = defineProps({
  part: { type: String, required: true },
  // `{file, fault, notes}` of what was chosen.
  one: { type: Object, default: null },
  needed: { type: Boolean, default: false },
  reading: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(["take", "drop"])
const { t } = useI18n()

const ICONS = { good: "i-carbon-checkmark", bad: "i-carbon-warning-alt", none: "i-carbon-image" }
const state = computed(() => (props.one?.fault ? "bad" : props.one ? "good" : "none"))
const input = ref(null)

function chosen(event) {
  const [file] = event.target.files
  // The same file can be chosen again after it was changed.
  event.target.value = ""
  if (file) emit("take", file)
}
</script>
