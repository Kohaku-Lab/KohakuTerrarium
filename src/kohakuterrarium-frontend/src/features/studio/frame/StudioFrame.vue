<template>
  <div class="kt-tap h-full w-full min-w-0 flex flex-col overflow-hidden" data-test="studio-frame">
    <TouchHeader v-if="compact" v-show="!cramped" test-id="studio-header" @back="$emit('back')">
      <template #title>
        <div class="flex-1 min-w-0 flex flex-col justify-center px-1.5">
          <h1 class="m-0 min-w-0 truncate kt-text-emphasis leading-5 font-semibold text-warm-800 dark:text-warm-100" :title="here.label" data-test="studio-here">
            <slot name="name">{{ here.label }}</slot>
          </h1>
          <p v-if="above.length" class="m-0 truncate kt-text-caption leading-4 text-warm-600 dark:text-warm-400" data-test="studio-above">{{ above.map((one) => one.label).join(" › ") }}</p>
        </div>
      </template>
      <template v-if="$slots.actions" #actions
        ><div class="shrink-0 mr-1.5 flex items-center gap-1"><slot name="actions" /></div
      ></template>
    </TouchHeader>
    <header v-else class="kt-v2-chrome kt-v2-line shrink-0 h-[52px] px-3 flex items-center gap-2 border-b min-w-0" data-region data-test="studio-header">
      <button type="button" class="shrink-0 h-9 w-9 rounded-lg flex items-center justify-center text-warm-600 dark:text-warm-300 hover:bg-iolite/10" :title="t('common.back')" :aria-label="t('common.back')" data-test="studio-back" @click="$emit('back')"><span class="i-carbon-arrow-left" /></button>
      <nav class="flex-1 min-w-0 flex items-center gap-1 kt-text-emphasis" :aria-label="t('raise.frame.where')">
        <template v-for="(one, i) in above" :key="i">
          <button type="button" class="min-w-8 max-w-[16rem] h-8 px-2 rounded-lg truncate text-warm-600 dark:text-warm-400 hover:bg-iolite/10 hover:text-iolite dark:hover:text-iolite-light" :title="one.label" :data-test="`studio-up-${i}`" @click="$emit('up', i)">{{ one.label }}</button>
          <span class="i-carbon-chevron-right shrink-0 kt-text-caption text-warm-500" />
        </template>
        <h1 class="m-0 min-w-0 px-2 truncate kt-text-emphasis font-semibold text-warm-800 dark:text-warm-100" :title="here.label" data-test="studio-here">
          <slot name="name">{{ here.label }}</slot>
        </h1>
      </nav>
      <slot name="actions" />
    </header>
    <slot name="note" />

    <div ref="bodyEl" class="flex-1 min-h-0 flex">
      <div v-show="!narrow || at === 'design'" v-bind="panel('design')" class="kt-pane flex-1 min-w-0 min-h-0 overflow-x-hidden overflow-y-auto overscroll-contain"><slot name="design" :narrow="narrow" /></div>
      <aside v-show="!narrow || at !== 'design'" class="relative min-w-0 min-h-0 flex flex-col" :class="narrow ? 'flex-1' : 'shrink-0 kt-v2-line border-l'" :style="narrow ? undefined : { width: `${width}px` }" data-test="studio-talks">
        <div v-if="!narrow" class="talks-grip absolute left-0 inset-y-0 w-1.5 -ml-[3px] z-10 cursor-col-resize hover:bg-iolite/30 focus-visible:bg-iolite-mark focus-visible:outline-none" :class="dragging ? 'bg-iolite/30' : ''" :aria-label="t('grip.width', { name: t('raise.frame.talks') })" :aria-description="t('grip.hint')" data-test="studio-talks-grip" v-bind="grip" />
        <div v-if="!narrow" class="kt-v2-chrome kt-v2-line shrink-0 flex border-b" role="tablist" :aria-label="t('raise.frame.talks')" @keydown="step($event, TALKS)">
          <button v-for="id in TALKS" :key="id" v-bind="tab(id, talk === id)" class="flex-1 min-w-0 px-3.5 py-2 flex items-center gap-2.5 text-left border-0 border-b-2 border-solid" :class="talk === id ? 'kt-v2-canvas border-iolite dark:border-iolite-mark text-warm-800 dark:text-warm-100' : 'border-transparent bg-transparent text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200'" @click="$emit('update:at', id)">
            <slot :name="`${id}-tab`" :active="talk === id" />
            <span v-if="!$slots[`${id}-tab`]" class="kt-text-body font-semibold truncate">{{ t(`raise.frame.${id}`) }}</span>
            <SideMark :mark="marks[id]" class="shrink-0" />
          </button>
        </div>
        <section v-for="id in TALKS" v-show="talk === id" :key="id" v-bind="panel(id)" class="kt-v2-canvas flex-1 min-w-0 min-h-0 flex flex-col"><slot v-if="seen.has(id)" :name="id" :shown="talk === id && (!narrow || at === id)" /></section>
        <div v-if="!narrow" class="kt-v2-canvas shrink-0 h-[env(safe-area-inset-bottom)]" />
      </aside>
    </div>

    <div v-if="narrow" v-show="!keyboard.isOpen.value" class="kt-v2-chrome kt-v2-edge shrink-0 flex border-t pb-[env(safe-area-inset-bottom)]" role="tablist" :aria-label="here.label" data-region data-bottom-bar data-test="studio-tabs" @keydown="step($event, ALL)">
      <button v-for="id in ALL" :key="id" v-bind="tab(id, at === id)" class="flex-1 min-w-0 min-h-[54px] [@media(max-height:480px)]:min-h-11 flex flex-col [@media(max-height:480px)]:flex-row items-center justify-center gap-0.5 [@media(max-height:480px)]:gap-2 kt-text-caption leading-[15px] whitespace-nowrap active:bg-warm-200/60 dark:active:bg-warm-800" :class="at === id ? 'text-iolite dark:text-iolite-light font-medium' : 'text-warm-600 dark:text-warm-400'" @click="$emit('update:at', id)">
        <span class="relative flex">
          <span :class="ICONS[id]" class="text-lg" />
          <span v-if="marks[id] === 'news' && at !== id" class="absolute -top-0.5 -right-1.5 w-2 h-2 rounded-full bg-iolite-mark" role="img" :aria-label="t('raise.changed')" data-test="studio-news" />
          <SideMark v-else :mark="marks[id]" class="absolute -top-1 left-full" />
        </span>
        {{ t(`raise.frame.${id}`) }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref, useId, watch } from "vue"

import { useNarrow } from "@/design/split/useNarrow"
import { useResizableWidth } from "@/design/split/useResizableWidth"
import TouchHeader from "@/features/phone/TouchHeader.vue"
import { useCramped } from "@/features/phone/useCramped"
import SideMark from "@/features/studio/raise/frame/SideMark.vue"
import { useShellKind } from "@/platform/device/useShellKind"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The page of what is open in Studio: its design (`design`) and two conversations beside
 * it, with the keeper (`maker`) and with the creature (`try`). In a narrow place the three
 * are tabs at the bottom. Every slot is drawn once and stays when the width changes; a
 * conversation is drawn when it is first looked at.
 */
const props = defineProps({
  /** What was looked at last: "design", "maker" or "try". */
  at: { type: String, default: "design" },
  /** Where this is, `{ label }` each, from the outermost to what is open. */
  path: { type: Array, required: true },
  /** For each of the three "news" (it changed unseen), "busy", "asks" (it waits for the user) or "". */
  marks: { type: Object, default: () => ({}) },
})
/** `up` has the place in `path` that was pressed. */
defineEmits(["update:at", "up", "back"])

/** Narrower than this (rem) the design and a conversation have no room beside each other. */
const NARROW = 58.75
const TALKS = ["maker", "try"]
const ALL = ["design", ...TALKS]
const ICONS = { design: "i-carbon-dashboard", maker: "i-carbon-chat", try: "i-carbon-play" }

const { t } = useI18n()
const uid = useId()
const keyboard = useSoftKeyboard()
const { compact, width: screen } = useShellKind()
const cramped = useCramped()
const bodyEl = ref(null)
const narrow = useNarrow(bodyEl, NARROW)
const initial = Math.round(Math.min(Math.max(screen.value * 0.27, 360), 520))
const { width, dragging, grip } = useResizableWidth({ key: "kt.studio.talkWidth", min: 320, max: 640, initial, edge: "left" })

const here = computed(() => props.path.at(-1) || { label: "" })
const above = computed(() => props.path.slice(0, -1))

const talk = ref(TALKS[0])
const seen = reactive(new Set())
watch(
  () => props.at,
  (at) => TALKS.includes(at) && (talk.value = at),
  { immediate: true },
)
watch(
  () => (narrow.value ? props.at : talk.value),
  (at) => seen.add(at),
  { immediate: true, flush: "post" },
)

const tab = (id, active) => ({ type: "button", role: "tab", id: `${uid}-tab-${id}`, tabindex: active ? 0 : -1, "aria-selected": active, "aria-controls": `${uid}-${id}`, "data-test": `studio-tab-${id}` })
const panel = (id) => ({ role: narrow.value || id !== "design" ? "tabpanel" : "region", id: `${uid}-${id}`, "aria-label": t(`raise.frame.${id}`), "data-test": `studio-${id}` })

/** The arrows go to the tab beside, as in every list of tabs. */
function step(event, ids) {
  const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
  if (!by) return
  const tabs = [...event.currentTarget.querySelectorAll("[role=tab]")]
  const next = tabs[(tabs.indexOf(document.activeElement) + by + ids.length) % ids.length]
  event.preventDefault()
  next.focus()
  next.click()
}
</script>

<style scoped>
/* A finger takes the grip from beside it, more on the side without buttons. */
@media (pointer: coarse) {
  .talks-grip::after {
    content: "";
    position: absolute;
    inset: 0 -8px 0 -20px;
  }
}
</style>
