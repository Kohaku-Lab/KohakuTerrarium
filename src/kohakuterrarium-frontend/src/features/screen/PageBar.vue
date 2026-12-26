<template>
  <div class="shrink-0 border-b kt-v2-line kt-text-caption text-warm-600 dark:text-warm-300" :class="isCompact ? '[@media(max-height:480px)]:flex flex-wrap' : ''" data-test="screen-page">
    <div class="flex items-center gap-1 px-2 pt-1 overflow-x-auto max-w-full box-border scrollbar-none" :aria-label="t('side.screen.title')" role="tablist">
      <div v-for="tab in tabs" :key="tab.id" class="group flex items-center min-w-0 max-w-48 shrink-0 h-7 rounded-md" :class="tab.id === front ? 'bg-warm-200/70 dark:bg-warm-800 text-warm-800 dark:text-warm-100' : 'hover:text-warm-800 dark:hover:text-warm-200'">
        <button type="button" role="tab" class="min-w-0 h-full truncate pl-2.5 pr-1.5" :aria-selected="tab.id === front" :title="tab.title || tab.url" :disabled="!usable" data-test="page-tab" @click="tab.id !== front && step({ do: 'tab', id: tab.id })">{{ nameOf(tab) }}</button>
        <button v-if="tabs.length > 1" type="button" class="shrink-0 w-6 h-full flex items-center justify-center text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" :aria-label="t('side.screen.page.closeTab', { name: nameOf(tab) })" :disabled="!usable" data-test="page-close" @click="step({ do: 'close_tab', id: tab.id })"><span class="i-carbon-close" /></button>
      </div>
      <button type="button" :class="ICON" :title="t('side.screen.page.newTab')" :aria-label="t('side.screen.page.newTab')" :disabled="!usable" data-test="page-new" @click="step({ do: 'new_tab' })"><span class="i-carbon-add" /></button>
    </div>
    <form class="flex-[1_1_18rem] min-w-0 flex items-center gap-1 px-2 py-1" @submit.prevent="go">
      <button v-for="one in WAYS" :key="one.id" type="button" :class="ICON" :title="t(`side.screen.page.${one.id}`)" :aria-label="t(`side.screen.page.${one.id}`)" :disabled="!usable || !front" :data-action="one.id" @click="step({ do: 'history', step: one.id })"><span :class="one.icon" /></button>
      <input ref="lineEl" v-model="typed" type="text" inputmode="url" enterkeyhint="go" autocomplete="off" autocapitalize="none" spellcheck="false" class="flex-1 min-w-0 px-2.5 rounded-md border kt-v2-edge kt-v2-panel outline-none text-ellipsis focus:border-iolite/60 text-warm-800 dark:text-warm-100" :class="isCompact ? 'h-9 kt-text-emphasis' : 'h-7'" :aria-label="t('side.screen.page.address')" :placeholder="t('side.screen.page.address')" :readonly="!usable" data-test="page-address" @focus="begin" @blur="editing = false" @keydown.esc.stop="lineEl.blur()" />
    </form>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import { useV2T } from "@/platform/i18n/sessionTexts"
import { useDensity } from "@/platform/device/useDensity"

/**
 * The tabs of a creature's browser and the address of the one in front (`front`, its id), in one row on a low screen where both fit.
 * With `addressFirst` the line has the keyboard at once when no page is open, unless that
 * would bring up the keyboard of a touch screen.
 */
const props = defineProps({
  tabs: { type: Array, required: true },
  front: { type: String, default: null },
  usable: { type: Boolean, default: false },
  addressFirst: { type: Boolean, default: false },
})
const emit = defineEmits(["step"])

const ICON = "shrink-0 w-7 h-7 max-md:w-9 max-md:h-9 flex items-center justify-center rounded-md text-warm-600 dark:text-warm-300 enabled:hover:bg-warm-200/60 dark:enabled:hover:bg-warm-800/60 disabled:opacity-50"
const BLANK = "about:blank"
const WAYS = [
  { id: "back", icon: "i-carbon-arrow-left" },
  { id: "forward", icon: "i-carbon-arrow-right" },
  { id: "reload", icon: "i-carbon-renew" },
]

const t = useV2T()
const { isCompact } = useDensity()
const lineEl = ref(null)
const typed = ref("")
const editing = ref(false)

const step = (one) => emit("step", one)
const url = computed(() => {
  const now = props.tabs.find((tab) => tab.id === props.front)?.url || ""
  return now === BLANK ? "" : now
})
const nameOf = (tab) => tab.title || (tab.url && tab.url !== BLANK ? tab.url : t("side.screen.page.newTab"))

function begin() {
  if (!props.usable) return
  editing.value = true
  lineEl.value.select()
}

function go() {
  const wanted = typed.value.trim()
  if (!wanted || !props.usable) return
  step({ do: "go", url: wanted })
  lineEl.value.blur()
}

onMounted(() => {
  if (props.addressFirst && !url.value && !matchMedia("(pointer: coarse)").matches) lineEl.value.focus({ preventScroll: true })
})
// An address that was typed and left shows the page's own again.
watch([url, editing], () => editing.value || (typed.value = url.value), { immediate: true })
</script>
