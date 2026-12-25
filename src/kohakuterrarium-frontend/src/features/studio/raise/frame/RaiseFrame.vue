<template>
  <div class="h-full w-full flex flex-col overflow-hidden" data-test="raise">
    <header class="kt-v2-line shrink-0 h-12 [@media(pointer:coarse)]:h-14 px-2 sm:px-3 flex items-center gap-1.5 border-b min-w-0">
      <button type="button" class="shrink-0 h-9 w-9 rounded-lg flex items-center justify-center text-warm-600 dark:text-warm-300 hover:bg-iolite/10" :title="t('raise.back')" :aria-label="t('raise.back')" data-test="creature-back" @click="$emit('back')"><span class="i-carbon-arrow-left" /></button>
      <slot name="face"><span :class="CREATURE_ICON" class="shrink-0 text-iolite dark:text-iolite-light" /></slot>
      <h1 class="min-w-0 kt-text-emphasis font-semibold text-warm-800 dark:text-warm-100" :class="narrow ? 'flex-1' : 'shrink-0 max-w-[50%]'">
        <button type="button" class="max-w-full h-8 px-1 rounded-lg truncate hover:bg-iolite/10" :title="t('raise.rename')" data-test="raise-name" @click="naming?.begin?.()"><InlineName ref="naming" :value="name" :rename="rename" /></button>
      </h1>
      <span v-if="!narrow" class="flex-1 min-w-0 kt-text-caption text-warm-500 truncate" :title="description">{{ description }}</span>
      <slot name="actions" />
    </header>
    <slot name="note" />

    <div v-if="$slots.whole" class="flex-1 min-h-0"><slot name="whole" /></div>
    <div v-show="!$slots.whole" ref="body" class="flex-1 min-h-0 flex flex-col">
      <div v-if="narrow" class="kt-v2-line shrink-0 px-3 py-2 flex flex-col gap-2 border-b">
        <Segments :data-control="built ? 'studio.sides' : null" :options="tabs" :model-value="tab" :label="t('raise.what')" test-id="raise-tab" class="!w-full [&>button]:flex-1" @update:model-value="pick">
          <template #after="{ option }"><SideMark :mark="marks[option.id]" /></template>
        </Segments>
        <div v-if="tab !== 'parts'" class="flex items-center gap-1 min-w-0 empty:hidden"><slot :name="`${side}-tools`" /></div>
      </div>
      <div class="flex-1 min-h-0 flex">
        <main v-show="!narrow || tab !== 'parts'" class="min-w-0 min-h-0 flex flex-col" :class="wide ? 'flex-[2_1_0]' : 'flex-1'">
          <div v-if="!narrow" class="kt-pane shrink-0 h-12 [@media(pointer:coarse)]:h-14 px-3 flex items-center gap-2 min-w-0">
            <Segments :data-control="built ? 'studio.sides' : null" :options="sides" :model-value="side" :label="t('raise.what')" test-id="raise-side" class="shrink-0" @update:model-value="$emit('update:side', $event)">
              <template #after="{ option }"><SideMark :mark="marks[option.id]" /></template>
            </Segments>
            <span class="flex-1" />
            <slot :name="`${side}-tools`" />
          </div>
          <div v-for="one in sides" v-show="side === one.id" :key="one.id" class="flex-1 min-h-0" :data-test="`raise-${one.id}`">
            <slot v-if="seen.has(one.id)" :name="one.id" />
          </div>
        </main>
        <aside v-show="!narrow || tab === 'parts'" class="relative min-h-0 min-w-0 flex flex-col" :class="[narrow ? 'flex-1' : 'kt-v2-panel kt-v2-line border-l', wide ? 'flex-[3_1_0]' : narrow ? '' : 'shrink-0']" :style="narrow || wide ? undefined : { width: `${width}px` }" data-test="raise-aside">
          <div v-if="!narrow && !wide" class="parts-grip absolute left-0 inset-y-0 w-1.5 -ml-[3px] z-10 cursor-col-resize hover:bg-iolite/30 focus-visible:bg-iolite-mark focus-visible:outline-none" :class="dragging ? 'bg-iolite/30' : ''" :aria-label="t('grip.width', { name: t('raise.parts') })" :aria-description="t('grip.hint')" data-test="raise-grip" v-bind="grip" />
          <slot name="parts" />
        </aside>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue"

import InlineName from "@/design/InlineName.vue"
import Segments from "@/design/choice/Segments.vue"
import { useNarrow } from "@/design/split/useNarrow"
import { useResizableWidth } from "@/design/split/useResizableWidth"
import { CREATURE_ICON } from "@/features/studio/app/studioKinds"
import SideMark from "@/features/studio/raise/frame/SideMark.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The page of one creature: a conversation in the middle, with it (`try`) or
 * about it (`build`), and its parts beside it. `wide` gives the parts more room
 * than the conversation. In a narrow place the three are tabs. The slot `whole` takes
 * the place of all three.
 */
const props = defineProps({
  name: { type: String, required: true },
  description: { type: String, default: "" },
  /** `(name) => Promise`; false or an error leaves the name as it was. */
  rename: { type: Function, required: true },
  /** "try" or "build". */
  side: { type: String, default: "build" },
  wide: { type: Boolean, default: false },
  /** For each conversation "busy", "asks" (it waits for the user) or "". */
  marks: { type: Object, default: () => ({}) },
  /** The keeper has made something and waits for what to do next. */
  built: { type: Boolean, default: false },
})
const emit = defineEmits(["update:side", "back"])

/** Narrower than this (rem) a conversation and the parts have no room beside each other. */
const NARROW = 46

const { t } = useI18n()
const body = ref(null)
const naming = ref(null)
const narrow = useNarrow(body, NARROW)
const { width, dragging, grip } = useResizableWidth({ key: "kt.studio.partsWidth", min: 280, max: 520, initial: 360, edge: "left" })

const sides = computed(() => [
  { id: "build", label: t("raise.side.build") },
  { id: "try", label: t("raise.side.try") },
])
const tabs = computed(() => [...sides.value, { id: "parts", label: t("raise.parts") }])
const onParts = ref(false)
const tab = computed(() => (onParts.value ? "parts" : props.side))

function pick(id) {
  onParts.value = id === "parts"
  if (id !== "parts") emit("update:side", id)
}

/** A conversation is drawn once it was looked at, and stays. */
const seen = reactive(new Set())
watch(
  () => props.side,
  (side) => seen.add(side),
  { immediate: true },
)
</script>

<style scoped>
/* A finger takes the grip from beside it, more on the side without buttons. */
@media (pointer: coarse) {
  .parts-grip::after {
    content: "";
    position: absolute;
    inset: 0 -8px 0 -20px;
  }
}
</style>
