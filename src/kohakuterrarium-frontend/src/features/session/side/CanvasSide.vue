<template>
  <div v-text-place="hasText && 'canvas'" class="h-full flex flex-col min-h-0" data-test="v2-side-canvas">
    <header class="canvas-bar kt-v2-line">
      <template v-if="alone">
        <span :class="active.icon" class="shrink-0 ml-1.5 mr-1 text-warm-500" />
        <span class="canvas-title-text"
          ><b>{{ active.name }}</b></span
        >
        <span class="canvas-title-text canvas-about ml-1.5" :title="alone.about.value" data-test="canvas-about">{{ alone.about.value }}</span>
      </template>
      <button v-else-if="active" type="button" class="canvas-title" :title="active.name" :aria-expanded="menu === 'entries'" data-test="canvas-title" @click="toggle('entries')">
        <span :class="active.icon" class="shrink-0 text-warm-500" />
        <span class="canvas-title-text"
          ><b>{{ active.name }}</b></span
        >
        <span class="i-carbon-chevron-down shrink-0 kt-text-micro text-warm-400" />
      </button>
      <span v-else class="canvas-title-text px-2">{{ v2t("side.canvas.title") }}</span>
      <button v-if="version" type="button" class="canvas-version" :class="{ 'canvas-version-old': older }" :aria-expanded="menu === 'versions'" data-test="canvas-versions" data-control="canvas.versions" @click="toggle('versions')">{{ t("pearl.version", { n: version.number }) }}</button>
      <span v-if="active?.draft" class="canvas-draft" data-test="canvas-draft">{{ t("pearl.writing", { size: formatBytes(active.draft.chars) }) }}</span>
      <span class="flex-1" />
      <button v-if="canPoint" type="button" class="canvas-btn canvas-point" :class="{ 'canvas-btn-on': pointing }" :title="t('pearl.point.title')" :aria-label="t('pearl.point.title')" :aria-pressed="pointing" data-test="canvas-point" data-control="canvas.point" @click="togglePointing">
        <span class="i-carbon-touch-1" /><span class="canvas-point-text">{{ t("pearl.point.title") }}</span>
      </button>
      <TextSizeButton v-if="hasText" place="canvas" class="w-7 h-7 rounded-md text-warm-500 hover:bg-warm-500/14" />
      <button v-if="canEdit" type="button" class="canvas-btn" :title="t('pearl.edit')" :aria-label="t('pearl.edit')" data-test="canvas-edit" @click="edit"><span class="i-carbon-edit" /></button>
      <button v-if="hasSource" type="button" class="canvas-btn" :class="{ 'canvas-btn-on': source }" :title="sourceLabel" :aria-label="sourceLabel" :aria-pressed="source" data-test="canvas-source" @click="toggleSource"><span class="i-carbon-code" /></button>
      <button v-if="actions.length" type="button" class="canvas-btn" :title="t('pearl.more')" :aria-label="t('pearl.more')" :aria-expanded="menu === 'more'" data-test="canvas-more" @click="toggle('more')"><span class="i-carbon-overflow-menu-horizontal" /></button>
      <button v-if="alone?.hasSession.value" type="button" class="canvas-btn canvas-session" :disabled="alone.opening.value" :title="t('pearl.openSession')" :aria-label="t('pearl.openSession')" data-test="canvas-session" data-control="canvas.session" @click="alone.openSession()">
        <span class="i-carbon-chat" /><span class="canvas-point-text">{{ t(alone.opening.value ? "pearl.list.opening" : "pearl.openSession") }}</span>
      </button>
      <button v-else-if="!alone && active?.pearl" type="button" class="canvas-btn" :title="t('pearl.alone')" :aria-label="t('pearl.alone')" data-test="canvas-alone" @click="canvas.openAlone(active.pearl)"><span class="i-carbon-launch" /></button>
      <button v-if="!alone" type="button" class="canvas-btn" :title="t('pearl.close')" :aria-label="t('pearl.close')" data-test="v2-side-close" @click="canvas.ctx.closeSide()"><span class="i-carbon-close" /></button>
      <template v-if="menu">
        <div class="fixed inset-0 z-20" data-test="canvas-menu-backdrop" @click="menu = ''" />
        <div ref="popEl" class="kt-v2-float kt-v2-edge canvas-pop" :class="menu === 'more' ? 'right-2' : 'left-2'"><CanvasLists v-bind="lists" v-on="listEvents" /></div>
      </template>
    </header>
    <p v-if="alone?.away.value" class="canvas-away" role="status" data-test="canvas-away">{{ t("pearl.awayCopy", { machine: alone.away.value }) }}</p>
    <PearlNotice v-if="older" :version="version" :comparing="comparing" :restorable="canvas.canRestore(active.pearl)" :busy="restoring" @compare="comparing = !comparing" @latest="canvas.select(active.key)" @restore="restore" />
    <PointingBar v-if="pointing" :kind="pointsAt" @cancel="pointing = false" />

    <div v-if="!active" class="flex-1 flex flex-col items-center justify-center gap-1.5 px-8 text-center" data-test="canvas-empty">
      <span class="i-carbon-application-web mb-1 text-2xl text-warm-400" />
      <b class="kt-text-body font-medium text-warm-700 dark:text-warm-200">{{ t("pearl.empty") }}</b>
      <span class="kt-text-caption text-warm-500">{{ t("pearl.what") }} {{ t("pearl.emptyHint") }}</span>
    </div>
    <div v-else class="flex-1 min-h-0" :data-control="pointing ? 'canvas.page' : null">
      <PearlEditor v-if="editing" :key="active.key" :pearl="active.pearl" />
      <PearlViewer v-else-if="active.pearl" :key="active.key" ref="viewer" :pearl="active.pearl" :version="version" :source="source" :compare="comparing && older" :pointing="pointing" @pointed="pointed" />
      <DraftViewer v-else-if="active.draft" :key="`${active.key}:${active.draft.index}`" :draft="active.draft" />
      <ArtifactViewer v-else :key="active.key" ref="viewer" :artifact="active.local" :source="source" />
    </div>
  </div>
</template>

<script setup>
import { ref } from "vue"

import { useLayer } from "@/design/layer/useLayer"
import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { useV2T } from "@/features/session/model/v2Strings"
import ArtifactViewer from "@/features/session/side/canvas/ArtifactViewer.vue"
import CanvasLists from "@/features/session/side/canvas/CanvasLists.vue"
import DraftViewer from "@/features/session/side/canvas/DraftViewer.vue"
import PearlEditor from "@/features/session/side/canvas/PearlEditor.vue"
import PearlNotice from "@/features/session/side/canvas/PearlNotice.vue"
import PointingBar from "@/features/session/side/canvas/PointingBar.vue"
import PearlViewer from "@/features/session/side/canvas/PearlViewer.vue"
import { useCanvasView } from "@/features/session/side/canvas/useCanvasView"
import { useI18n } from "@/platform/i18n/i18n"
import { vTextPlace } from "@/platform/textSize/textPlace"

/**
 * The canvas beside the chat, or on a page of its own: one header line (what is open, its
 * version, point, edit, source, more), the notice above an earlier version, and the open
 * entry at full size, or its editor.
 */
const { t } = useI18n()
const v2t = useV2T()
const { canvas, viewer, menu, source, comparing, restoring, active, version, older, editing, canEdit, edit, canPoint, pointing, pointsAt, togglePointing, pointed, hasSource, hasText, sourceLabel, actions, lists, listEvents, toggle, toggleSource, restore } = useCanvasView()
// What a page of its own adds, or null beside a conversation.
const { alone } = canvas

const popEl = ref(null)
useLayer(popEl, { close: () => (menu.value = "") })
</script>

<style scoped>
.canvas-bar {
  position: relative;
  display: flex;
  flex: none;
  align-items: center;
  gap: 0.125rem;
  height: 2.5rem;
  padding: 0 0.5rem;
  border-bottom-width: 1px;
  color: var(--color-text, inherit);
  font-size: var(--kt-fs-body);
}
.canvas-title {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  min-width: 0;
  height: 1.75rem;
  padding: 0 0.375rem;
  border-radius: 0.375rem;
}
.canvas-title-text {
  min-width: 0;
  overflow: hidden;
  line-height: 1.25;
  text-align: left;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  white-space: nowrap;
}
.canvas-title-text > * {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
}
.canvas-title-text > b {
  font-weight: 500;
}
.canvas-about {
  flex-shrink: 1000;
  color: var(--color-text-muted, #7a7570);
  font-size: var(--kt-fs-caption);
}
.canvas-away {
  flex: none;
  margin: 0;
  padding: 0.5rem 0.75rem;
  background: var(--kg-wash-amber);
  color: var(--kg-ink-amber);
  font-size: var(--kt-fs-body);
}
.canvas-title:hover,
.canvas-version:hover,
.canvas-btn:hover {
  background: rgba(140, 130, 120, 0.14);
}
.canvas-version {
  flex: none;
  height: 1.75rem;
  padding: 0 0.5rem;
  border-radius: 0.375rem;
  color: var(--color-text-muted, #7a7570);
  font-size: var(--kt-fs-caption);
  font-variant-numeric: tabular-nums;
}
.canvas-draft {
  flex: none;
  padding: 0 0.5rem;
  color: var(--kg-ink-amber);
  font-size: var(--kt-fs-caption);
  font-variant-numeric: tabular-nums;
}
.canvas-version-old {
  background: var(--kg-wash-amber);
  color: var(--kg-ink-amber);
}
.canvas-btn {
  display: grid;
  flex: none;
  place-items: center;
  width: 1.75rem;
  height: 1.75rem;
  border-radius: 0.375rem;
  color: var(--color-text-muted, #7a7570);
}
.canvas-btn-on {
  background: var(--kg-wash-iolite);
  color: var(--kg-ink-iolite);
}
.canvas-bar {
  container-type: inline-size;
}
.canvas-point,
.canvas-session {
  grid-auto-flow: column;
  gap: 0.375rem;
}
.canvas-point-text {
  display: none;
  font-size: var(--kt-fs-caption);
  white-space: nowrap;
}
@container (min-width: 34rem) {
  .canvas-point,
  .canvas-session {
    width: auto;
    padding: 0 0.5rem;
  }
  .canvas-point-text {
    display: inline;
  }
}
.canvas-pop {
  position: absolute;
  top: calc(100% + 0.25rem);
  z-index: 21;
  width: min(19rem, calc(100% - 1rem));
  max-height: min(26rem, 70vh);
  overflow-y: auto;
  border-width: 1px;
  border-radius: 0.75rem;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.18);
}
</style>
