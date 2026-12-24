<template>
  <aside class="kt-v2-panel kt-v2-edge relative h-full shrink-0 flex flex-col border-l" :style="{ width: isPinnedWidget ? `${widgetPx}px` : `${widthPct}%`, maxWidth: `${MAX_PCT}%` }" data-region :aria-label="showsMembers ? `# ${channel}` : title" data-test="v2-side">
    <div class="kt-v2-grip -left-[5px]" :class="{ 'is-dragging': dragging }" data-test="v2-side-grip" @pointerdown="startDrag" />
    <!-- The canvas draws its own header line. -->
    <header v-if="side.kind !== 'canvas'" class="kt-v2-line h-10 shrink-0 flex items-center gap-2 px-3 border-b kt-text-body font-medium text-warm-700 dark:text-warm-200">
      <HelperMark :kind="side.kind === 'subagent' ? 'axolotl' : ''"><span :class="showsMembers ? 'i-carbon-user-multiple' : icon" class="text-warm-500" /></HelperMark>
      <span class="truncate">{{ showsMembers ? `# ${channel}` : title }}</span>
      <span class="flex-1" />
      <button v-if="isPinnedWidget && channel" class="i-carbon-user-multiple" :class="showsMembers ? 'text-iolite dark:text-iolite-light' : 'text-warm-400 hover:text-warm-700 dark:hover:text-warm-200'" :title="t(showsMembers ? 'members.hide' : 'members.show')" :aria-label="t('members.show')" :aria-pressed="showsMembers" data-test="v2-side-members" @click="membersWanted = !membersWanted" />
      <button v-if="isPinnedWidget" class="i-carbon-pin-filled text-iolite dark:text-iolite-light hover:text-warm-700 dark:hover:text-warm-200" :title="t('side.unpin')" :aria-label="t('side.unpin')" data-test="v2-side-unpin" @click="unpin" />
      <button class="i-carbon-close text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('side.close')" data-test="v2-side-close" @click="ctx.closeSide()" />
    </header>
    <div class="flex-1 min-h-0 overflow-hidden">
      <MembersPanel v-if="showsMembers" inside :channel="channel" />
      <component :is="WIDGETS[side.payload.id]" v-else-if="isPinnedWidget && WIDGETS[side.payload.id]" mode="side" />
      <component :is="dockPanelComponent(side.payload.id)" v-else-if="isPinnedWidget && dockPanelComponent(side.payload.id)" />
      <component :is="SIDES[side.kind]" v-else-if="SIDES[side.kind]" :payload="side.payload" />
    </div>
  </aside>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from "vue"

import HelperMark from "@/features/looks/helpers/HelperMark.vue"
import MembersPanel from "@/features/room/members/MembersPanel.vue"
import { SIDES, WIDGETS } from "@/features/session/model/registry"
import { dockPanelComponent, dockPanelTitle } from "@/ext/kinds/dockPanels"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/features/session/model/v2Strings"
import { baseName } from "@/features/session/model/workspace/languageOf"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

/**
 * The side view beside the chat column: a side content (canvas, file, sub-agent,
 * conversation peek, drive, terminal, creature's screen, graph) or a pinned widget, in a
 * frame resizable up to 60% of the chat tab's width, from 30%, or from the width of a
 * narrow window for a pinned widget. While `channel` is the open conversation, a button
 * in the head of a pinned widget shows its members there and brings the widget back.
 */
const props = defineProps({
  side: { type: Object, required: true },
  channel: { type: String, default: "" },
})

const MIN_PCT = 30
const MAX_PCT = 60
const WIDTH_KEY = "kt.v2.side.width"
const MIN_WIDGET_PX = 272
const WIDGET_WIDTH_KEY = "kt.v2.window.width"
const ctx = useSessionV2()
const t = useV2T()

const isPinnedWidget = computed(() => props.side.kind === "widget")
const membersWanted = ref(false)
const showsMembers = computed(() => membersWanted.value && isPinnedWidget.value && !!props.channel)
const title = computed(() => {
  const { kind, payload } = props.side
  if (isPinnedWidget.value) return dockPanelTitle(payload.id, () => t(`widget.${payload.id}.title`))
  return (kind === "file" && baseName(payload.path)) || t(`side.${kind}.title`)
})

const SIDE_ICONS = {
  file: "i-carbon-document",
  subagent: "i-carbon-bot",
  peek: "i-carbon-chat",
  drive: "i-carbon-task",
  terminal: "i-carbon-terminal",
  screen: "i-carbon-screen",
  graph: "i-carbon-network-3",
  widget: "i-carbon-apps",
  widgets: "i-carbon-apps",
  question: "i-carbon-help",
}
const icon = computed(() => SIDE_ICONS[props.side.kind] || "i-carbon-side-panel-open")

const clamp = (v) => Math.max(MIN_PCT, Math.min(MAX_PCT, v))
const widthPct = ref(clamp(Number(readLocalPref(WIDTH_KEY)) || 42))
const widgetPx = ref(Math.max(MIN_WIDGET_PX, Number(readLocalPref(WIDGET_WIDTH_KEY)) || 352))
const dragging = ref(false)
let stopDrag = () => {}

// Pointer capture keeps the drag on the grip even over iframes (HTML artifacts) and ends it on cancel.
function startDrag(e) {
  const grip = e.currentTarget
  const host = grip.parentElement?.parentElement
  if (!host) return
  e.preventDefault()
  dragging.value = true
  grip.setPointerCapture?.(e.pointerId)
  const rect = host.getBoundingClientRect()
  const pinned = isPinnedWidget.value
  const onMove = (ev) => {
    const share = (rect.right - ev.clientX) / rect.width
    if (pinned) widgetPx.value = Math.round(Math.max(MIN_WIDGET_PX, Math.min(MAX_PCT / 100, share) * host.offsetWidth))
    else widthPct.value = clamp(share * 100)
  }
  const onUp = () => {
    dragging.value = false
    if (pinned) writeLocalPref(WIDGET_WIDTH_KEY, String(widgetPx.value))
    else writeLocalPref(WIDTH_KEY, String(Math.round(widthPct.value)))
    stopDrag()
  }
  stopDrag = () => {
    document.removeEventListener("pointermove", onMove)
    document.removeEventListener("pointerup", onUp)
    document.removeEventListener("pointercancel", onUp)
    stopDrag = () => {}
  }
  document.addEventListener("pointermove", onMove)
  document.addEventListener("pointerup", onUp)
  document.addEventListener("pointercancel", onUp)
}

function unpin() {
  const id = props.side.payload.id
  ctx.closeSide()
  ctx.openWidget(id)
}

onBeforeUnmount(() => stopDrag())
</script>
