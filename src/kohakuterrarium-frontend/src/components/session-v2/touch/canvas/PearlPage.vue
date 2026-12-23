<template>
  <TouchPage :scroll="false" test-id="pearl-page" @back="$emit('back')">
    <template #title>
      <button v-if="active" type="button" class="flex-1 min-w-0 h-12 px-1.5 flex flex-col justify-center text-left rounded-lg active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="`${active.name}. ${v2t('side.canvas.title')}`" data-test="canvas-title" @click="toggle('entries')">
        <span class="flex items-center gap-1 min-w-0 text-base leading-5 font-semibold text-warm-800 dark:text-warm-100"
          ><span class="truncate" data-test="touch-title">{{ active.name }}</span
          ><span class="i-carbon-chevron-down text-xs text-warm-400 shrink-0"
        /></span>
        <span v-if="version" class="block truncate text-[12.5px] leading-4 text-warm-600 dark:text-warm-400">{{ t(`pearl.kind.${active.pearl.kind}`) }} · {{ t("pearl.version", { n: version.number }) }}</span>
      </button>
      <h1 v-else class="flex-1 min-w-0 px-1.5 truncate text-base font-semibold text-warm-800 dark:text-warm-100" data-test="touch-title">{{ v2t("side.canvas.title") }}</h1>
    </template>
    <template v-if="more.length" #actions>
      <button type="button" :class="ACTION" :aria-label="t('pearl.more')" data-test="canvas-more" @click="toggle('more')"><span class="i-carbon-overflow-menu-horizontal text-lg" /></button>
    </template>

    <PearlNotice v-if="older" :version="version" :comparing="comparing" :restorable="canvas.canRestore(active.pearl)" :busy="restoring" @compare="comparing = !comparing" @latest="canvas.select(active.key)" @restore="restore" />
    <p v-if="!active" class="px-4 py-6 text-sm text-warm-600 dark:text-warm-400" data-test="canvas-empty">{{ t("pearl.empty") }}. {{ t("pearl.emptyHint") }}</p>
    <div v-else class="flex-1 min-h-0">
      <PearlViewer v-if="active.pearl" :key="active.key" ref="viewer" :pearl="active.pearl" :version="version" :tab="canvas.tabOf(active.pearl.creature)" :source="source" :compare="comparing && older" />
      <ArtifactViewer v-else :key="active.key" ref="viewer" :artifact="active.local" :source="source" />
    </div>

    <footer v-if="active && !room.tight.value && steps.length" :class="FOOT">
      <button v-for="step in steps" :key="step.id" type="button" class="flex-1 min-w-0 h-[52px] rounded-xl flex flex-col items-center justify-center gap-0.5 text-warm-700 dark:text-warm-300 active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`canvas-${step.id}`" @click="act(step.id)">
        <span :class="step.icon" class="text-lg shrink-0" /><span class="max-w-full truncate px-1 text-[12.5px] leading-4">{{ step.label }}</span>
      </button>
    </footer>

    <AppSheet v-if="menu" :title="sheetTitle" test-id="canvas-sheet" @close="menu = ''"><CanvasLists v-bind="lists" :actions="more" v-on="{ ...listEvents, action: act }" /></AppSheet>
  </TouchPage>
</template>

<script setup>
import { computed } from "vue"

import AppSheet from "@/components/common/sheet/AppSheet.vue"
import { useV2T } from "@/components/session-v2/model/v2Strings"
import ArtifactViewer from "@/components/session-v2/side/canvas/ArtifactViewer.vue"
import CanvasLists from "@/components/session-v2/side/canvas/CanvasLists.vue"
import PearlNotice from "@/components/session-v2/side/canvas/PearlNotice.vue"
import PearlViewer from "@/components/session-v2/side/canvas/PearlViewer.vue"
import { useCanvasView } from "@/components/session-v2/side/canvas/useCanvasView"
import { ACTION, FOOT } from "@/components/session-v2/touch/files/look"
import { useSessionRoom } from "@/components/session-v2/touch/useSessionRoom"
import TouchPage from "@/components/shell/touch/TouchPage.vue"
import { useI18n } from "@/utils/i18n"

/**
 * The canvas on a page of its own: the open pearl on the whole screen, its
 * name leading to the others, and its lists as sheets. Lying flat, a phone
 * has no footer; what it holds is under More then.
 */
defineEmits(["back"])

const { t } = useI18n()
const v2t = useV2T()
const room = useSessionRoom()
const { canvas, viewer, menu, source, comparing, restoring, active, version, older, hasSource, sourceLabel, actions, lists, listEvents, toggle, run, restore } = useCanvasView()

const steps = computed(() => [version.value && { id: "versions", icon: "i-carbon-time", label: t("pearl.versions") }, hasSource.value && { id: "source", icon: source.value ? "i-carbon-view" : "i-carbon-code", label: sourceLabel.value }].filter(Boolean))
const more = computed(() => (room.tight.value ? [...steps.value, ...actions.value] : actions.value))
const sheetTitle = computed(() => ({ entries: v2t("side.canvas.title"), versions: t("pearl.versions") })[menu.value] || active.value?.name || "")

function act(id) {
  if (id === "versions") menu.value = "versions"
  else run(id)
}
</script>
