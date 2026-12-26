<template>
  <component :is="alone ? TouchFrame : TouchPage" v-bind="alone ? {} : { scroll: false }" test-id="pearl-page" @back="$emit('back')">
    <template #title>
      <div v-if="alone" class="flex-1 min-w-0 px-1.5 flex flex-col justify-center">
        <h1 class="m-0 truncate text-base leading-5 font-semibold text-warm-800 dark:text-warm-100" data-test="touch-title">{{ active.name }}</h1>
        <span class="block truncate text-[12.5px] leading-4 text-warm-600 dark:text-warm-400">{{ t("pearl.version", { n: version.number }) }} · {{ alone.about.value }}</span>
      </div>
      <button v-else-if="active" type="button" class="flex-1 min-w-0 h-12 [@media(hover:hover)_and_(pointer:fine)]:flex-initial [@media(hover:hover)_and_(pointer:fine)]:mr-auto [@media(hover:hover)_and_(pointer:fine)]:h-10 px-1.5 flex flex-col justify-center text-left rounded-lg active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="`${active.name}. ${v2t('side.canvas.title')}`" data-test="canvas-title" @click="toggle('entries')">
        <span class="flex items-center gap-1 min-w-0 text-base leading-5 font-semibold text-warm-800 dark:text-warm-100"
          ><span class="truncate" data-test="touch-title">{{ active.name }}</span
          ><span class="i-carbon-chevron-down text-xs text-warm-400 shrink-0"
        /></span>
        <span v-if="version" class="block truncate text-[12.5px] leading-4 text-warm-600 dark:text-warm-400">{{ t(`pearl.kind.${active.pearl.kind}`) }} · {{ t("pearl.version", { n: version.number }) }}</span>
        <span v-else-if="active.draft" class="block truncate text-[12.5px] leading-4 text-amber-shadow dark:text-amber-light" data-test="canvas-draft">{{ t("pearl.writing", { size: formatBytes(active.draft.chars) }) }}</span>
      </button>
      <h1 v-else class="flex-1 min-w-0 px-1.5 truncate text-base font-semibold text-warm-800 dark:text-warm-100" data-test="touch-title">{{ v2t("side.canvas.title") }}</h1>
    </template>
    <template v-if="more.length || hasText" #actions>
      <TextSizeButton v-if="hasText" place="canvas" :class="ACTION" class="text-lg" />
      <button v-if="more.length" type="button" :class="ACTION" :aria-label="t('pearl.more')" data-test="canvas-more" @click="toggle('more')"><span class="i-carbon-overflow-menu-horizontal text-lg" /></button>
    </template>

    <p v-if="alone?.away.value" class="m-0 shrink-0 px-4 py-2 text-[13px] leading-5 bg-[var(--kg-wash-amber)] text-[var(--kg-ink-amber)]" role="status" data-test="canvas-away">{{ t("pearl.awayCopy", { machine: alone.away.value }) }}</p>
    <PearlNotice v-if="older" :version="version" :comparing="comparing" :restorable="canvas.canRestore(active.pearl)" :busy="restoring" @compare="comparing = !comparing" @latest="canvas.select(active.key)" @restore="restore" />
    <PointingBar v-if="pointing" :kind="pointsAt" @cancel="pointing = false" />
    <p v-if="!active" class="px-4 py-6 text-sm text-warm-600 dark:text-warm-400" data-test="canvas-empty">{{ t("pearl.empty") }}. {{ t("pearl.emptyHint") }}</p>
    <div v-else class="flex-1 min-h-0" :data-control="pointing ? 'canvas.page' : null">
      <PearlViewer v-if="active.pearl" :key="active.key" ref="viewer" :pearl="active.pearl" :version="version" :source="source" :compare="comparing && older" :pointing="pointing" @pointed="pointed" />
      <DraftViewer v-else-if="active.draft" :key="`${active.key}:${active.draft.index}`" :draft="active.draft" />
      <ArtifactViewer v-else :key="active.key" ref="viewer" :artifact="active.local" :source="source" />
    </div>

    <div v-if="composer" class="kt-v2-chrome kt-v2-line shrink-0 border-t px-2.5 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))]" data-test="canvas-composer"><ChatComposerBar :composer="composer" :chat="ctx.chat" :tab-key="ctx.chat.activeTab" @pick-file="ctx.openSide('files', { pick: true })" /></div>
    <footer v-else-if="active && !room.tight.value && steps.length" :class="FOOT">
      <button v-for="step in steps" :key="step.id" type="button" class="flex-1 min-w-0 h-[52px] rounded-xl flex flex-col items-center justify-center gap-0.5 active:bg-warm-200/60 dark:active:bg-warm-800" :class="step.id === 'point' ? 'text-iolite dark:text-iolite-light font-semibold' : 'text-warm-700 dark:text-warm-300'" :data-test="`canvas-${step.id}`" :data-control="{ versions: 'canvas.versions', point: 'canvas.point', session: 'canvas.session' }[step.id]" @click="act(step.id)">
        <span :class="step.icon" class="text-lg shrink-0" /><span class="max-w-full truncate px-1 text-[12.5px] leading-4">{{ step.label }}</span>
      </button>
    </footer>

    <AppSheet v-if="menu" :title="sheetTitle" test-id="canvas-sheet" @close="menu = ''"><CanvasLists v-bind="lists" :actions="more" v-on="{ ...listEvents, action: act }" /></AppSheet>
  </component>
</template>

<script setup>
import { computed, ref } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import ChatComposerBar from "@/features/session/chat/composer/ChatComposerBar.vue"
import { useV2T } from "@/platform/i18n/sessionTexts"
import ArtifactViewer from "@/features/session/side/canvas/ArtifactViewer.vue"
import CanvasLists from "@/features/session/side/canvas/CanvasLists.vue"
import DraftViewer from "@/features/session/side/canvas/DraftViewer.vue"
import PearlNotice from "@/features/session/side/canvas/PearlNotice.vue"
import PointingBar from "@/features/session/side/canvas/PointingBar.vue"
import PearlViewer from "@/features/session/side/canvas/PearlViewer.vue"
import { useCanvasView } from "@/features/session/side/canvas/useCanvasView"
import { ACTION, FOOT } from "@/features/session/touch/files/look"
import { useSessionRoom } from "@/features/session/touch/useSessionRoom"
import TouchFrame from "@/features/phone/TouchFrame.vue"
import TouchPage from "@/features/phone/TouchPage.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The canvas on a page over the session, or one pearl by itself on a tab: the open pearl on the whole screen, its
 * name leading to the others, and its lists as sheets. Lying flat, a phone
 * has no footer; what it holds is under More then. Once the user pointed at a
 * place, the composer is here, and sending leads back to the conversation.
 */
defineEmits(["back"])

const { t } = useI18n()
const v2t = useV2T()
const room = useSessionRoom()
const { canvas, viewer, menu, source, comparing, restoring, active, version, older, canPoint, pointing, pointsAt, pointed, hasSource, sourceLabel, actions, lists, listEvents, toggle, run, restore } = useCanvasView()
const { ctx, alone } = canvas

const steps = computed(() => [version.value && { id: "versions", icon: "i-carbon-time", label: t("pearl.versions") }, hasSource.value && { id: "source", icon: source.value ? "i-carbon-view" : "i-carbon-code", label: sourceLabel.value }, canPoint.value && { id: "point", icon: "i-carbon-touch-1", label: t("pearl.point.short") }, alone?.hasSession.value && { id: "session", icon: "i-carbon-chat", label: t("pearl.openSession") }].filter(Boolean))
const others = computed(() => [!alone && !!active.value?.pearl && { id: "alone", icon: "i-carbon-launch", label: t("pearl.alone") }, ...actions.value].filter(Boolean))
const more = computed(() => (room.tight.value ? [...steps.value, ...others.value] : others.value))
const sheetTitle = computed(() => ({ entries: v2t("side.canvas.title"), versions: t("pearl.versions") })[menu.value] || active.value?.name || "")

const composerEl = ref(null)
const shared = computed(() => {
  const own = ctx?.column.actions.value?.composer
  if (!own) return null
  async function send() {
    await own.send()
    if (!own.attachments.value.length) ctx.setTab("chat")
  }
  return { ...own, composerEl, send }
})
// The composer of the conversation, while its draft points at the open pearl.
const composer = computed(() => (shared.value?.attachments.value.some((one) => one.kind === "pointing" && one.pearlKey === active.value?.key) ? shared.value : null))

function act(id) {
  if (id === "versions") menu.value = "versions"
  else run(id)
}
</script>
