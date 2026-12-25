<template>
  <div class="st kt-tap h-full w-full flex flex-col overflow-hidden" data-test="raise">
    <header v-show="!cramped" class="st-head" data-region>
      <button type="button" class="st-plus !ml-0 shrink-0" :title="backTitle" :aria-label="backTitle" data-test="creature-back" @click="$emit('back')"><span class="i-carbon-arrow-left kt-text-emphasis" /></button>
      <span class="st-face is-small"><slot name="face" /></span>
      <h1 class="st-crumbs kt-text-emphasis font-semibold">
        <template v-if="above">
          <button type="button" class="st-crumb tight:hidden" data-test="raise-team-back" @click="$emit('top')">{{ above }}</button>
          <span class="i-carbon-chevron-right tight:hidden shrink-0 st-mute kt-text-caption" aria-hidden="true" />
        </template>
        <template v-if="within">
          <button type="button" class="st-crumb tight:hidden" data-test="raise-parts-back" @click="$emit('up')">{{ name }}</button>
          <span class="i-carbon-chevron-right tight:hidden shrink-0 st-mute kt-text-caption" aria-hidden="true" />
          <span class="st-crumb font-mono !font-medium">{{ within }}</span>
        </template>
        <button v-else type="button" class="st-crumb !text-inherit" :title="t('raise.rename')" data-test="raise-name" @click="naming?.begin?.()"><InlineName ref="naming" :value="name" :rename="rename" /></button>
      </h1>
      <span class="ml-auto shrink-0 flex items-center gap-2"><slot name="actions" :narrow="narrow" /><component :is="HeaderPill" v-if="HeaderPill && compact" short /></span>
    </header>

    <div v-if="$slots.whole" class="flex-1 min-h-0"><slot name="whole" /></div>
    <div v-show="!$slots.whole" ref="body" class="st-work" :class="{ 'is-one': narrow }" :style="narrow ? undefined : { gridTemplateColumns: `minmax(0, 1fr) ${width}px` }">
      <div v-show="!narrow || pane === 'design'" ref="design" class="st-design" data-test="raise-design"><slot name="design" /></div>
      <aside v-show="!narrow || pane !== 'design'" class="st-aside relative" data-test="raise-aside">
        <div v-if="!narrow" class="absolute left-0 inset-y-0 w-1.5 -ml-[3px] z-10 cursor-col-resize hover:bg-iolite/30 focus-visible:bg-iolite-mark focus-visible:outline-none" :class="dragging ? 'bg-iolite/30' : ''" :aria-label="t('grip.width', { name: t('design.talk') })" :aria-description="t('grip.hint')" data-test="raise-grip" v-bind="grip" />
        <div v-if="!narrow" class="st-tabs" role="tablist" :aria-label="t('raise.what')" @keydown="toNextTab">
          <button v-for="one in talks" :key="one.id" type="button" role="tab" class="st-tab" :aria-selected="side === one.id" :tabindex="side === one.id ? 0 : -1" v-bind="one.control" :data-test="`raise-side-${one.id}`" @click="$emit('update:side', one.id)">
            <span class="st-face"><slot :name="`${one.id}-face`" /></span>
            <span class="min-w-0">
              <span class="block kt-text-body font-semibold truncate">{{ one.label }}<SideMark :mark="marks[one.id]" /></span>
              <span class="block kt-text-caption st-mute truncate">{{ one.about }}</span>
            </span>
          </button>
        </div>
        <div v-for="one in talks" v-show="side === one.id" :key="one.id" class="flex-1 min-h-0" :data-test="`raise-${one.id}`">
          <slot v-if="seen.has(one.id)" :name="one.id" :narrow="narrow" />
        </div>
      </aside>
    </div>
    <nav v-if="narrow && !$slots.whole" v-show="!keyboard.isOpen.value" class="st-below" role="tablist" :aria-label="t('raise.what')" data-region data-bottom-bar @keydown="toNextTab">
      <button v-for="one in panes" :key="one.id" type="button" role="tab" class="kt-text-micro" :class="{ 'st-news': one.id === 'design' && news && pane !== 'design' }" :aria-selected="pane === one.id" :tabindex="pane === one.id ? 0 : -1" v-bind="one.control" :data-test="`raise-tab-${one.id}`" @click="pick(one.id)">
        <span :class="one.icon" class="kt-text-h2" aria-hidden="true" /><span>{{ one.label }}<SideMark :mark="marks[one.id] || ''" /></span>
      </button>
    </nav>
  </div>
</template>

<script setup>
import { computed, inject, nextTick, reactive, ref, watch } from "vue"

import "@/features/studio/design/design.css"
import InlineName from "@/design/InlineName.vue"
import { useNarrow } from "@/design/split/useNarrow"
import { useResizableWidth } from "@/design/split/useResizableWidth"
import { HEADER_PILL } from "@/features/phone/headerPill"
import { useCramped } from "@/features/phone/useCramped"
import SideMark from "@/features/studio/design/frame/SideMark.vue"
import { useShellKind } from "@/platform/device/useShellKind"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * A page on which something is made: the design, and beside it the talk with the keeper (`build`)
 * or with what is made (`try`). With little room it is one of the three at a time. The slot
 * `whole` takes the place of all.
 */
const props = defineProps({
  name: { type: String, required: true },
  /** The team it is open in, "" for none. */
  above: { type: String, default: "" },
  /** The part of it that is open, "" for none. */
  within: { type: String, default: "" },
  /** `(name) => Promise`; false or an error leaves the name as it was. */
  rename: { type: Function, required: true },
  /** "build" or "try". */
  side: { type: String, default: "build" },
  /** Another number when that side comes to the front. */
  forward: { type: Number, default: 0 },
  /** For each conversation "busy", "asks" (it waits for the user) or "". */
  marks: { type: Object, default: () => ({}) },
  /** Changed whenever the design did; null while that is not known. */
  changed: { type: String, default: null },
})
const emit = defineEmits(["update:side", "back", "up", "top"])

/** Narrower than this (rem) the design has no room beside a conversation. */
const NARROW = 58.75

const { t } = useI18n()
const keyboard = useSoftKeyboard()
const cramped = useCramped()
const { compact } = useShellKind()
// What waits for the user anywhere, as every header of the touch shell has it.
const HeaderPill = inject(HEADER_PILL, null)
const body = ref(null)
const naming = ref(null)
const design = ref(null)
const narrow = useNarrow(body, NARROW)
const { width, dragging, grip } = useResizableWidth({ key: "kt.studio.talkWidth", min: 340, max: 640, initial: 420, edge: "left" })

const backTitle = computed(() => (props.within ? t("design.up", { name: props.name }) : props.above ? t("design.up", { name: props.above }) : t("raise.back")))
const talks = computed(() => [
  { id: "build", control: { "data-control": "studio.keeper" }, icon: "i-carbon-chat", label: t("raise.talk.keeper.name"), about: t("design.keeper.about") },
  { id: "try", control: { "data-control": "studio.try" }, icon: "i-carbon-play", label: t("raise.side.try"), about: t("design.try.about", { name: props.name }) },
])
const panes = computed(() => [{ id: "design", control: { "data-control": "studio.design" }, icon: "i-carbon-tools", label: t("design.tab") }, ...talks.value])

const onDesign = ref(!props.forward)
const pane = computed(() => (onDesign.value ? "design" : props.side))
const news = ref(false)

function pick(id) {
  onDesign.value = id === "design"
  if (id === "design") news.value = false
  else emit("update:side", id)
}
watch(
  () => props.forward,
  () => (onDesign.value = false),
)
watch(
  () => props.changed,
  (now, before) => {
    if (!now) news.value = false
    else if (before !== null) news.value = !onDesign.value
  },
)

/** The arrows go to the tab beside, as in every list of tabs. */
function toNextTab(event) {
  const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
  if (!by) return
  const tabs = [...event.currentTarget.querySelectorAll("[role=tab]")]
  const next = tabs[(tabs.indexOf(document.activeElement) + by + tabs.length) % tabs.length]
  event.preventDefault()
  next.focus()
  next.click()
}

/** A part begins at its top, and the way back leads to where one was. */
let left = 0
watch(
  () => [props.above && props.name, props.within].filter(Boolean).join("/"),
  async (now, before) => {
    if (!before) left = design.value.scrollTop
    await nextTick()
    design.value.scrollTop = now ? 0 : left
  },
)

/** A conversation is drawn once it was looked at, and stays. */
const seen = reactive(new Set())
watch(
  () => props.side,
  (side) => seen.add(side),
  { immediate: true },
)
</script>
