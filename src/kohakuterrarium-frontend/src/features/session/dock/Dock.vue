<template>
  <div ref="rootEl" class="relative flex flex-col items-end gap-2" data-test="v2-dock">
    <div v-if="moreOpen" ref="menuEl" role="menu" :aria-label="t('dock.more')" class="kt-tap kt-v2-float kt-v2-edge absolute bottom-full right-0 z-10 mb-2 rounded-lg border shadow-lg py-1 w-52 overflow-y-auto" :style="{ maxHeight: `${room}px` }" data-test="v2-dock-more-menu">
      <button v-for="item in more" :key="item.id" role="menuitem" class="w-full flex items-center gap-2 px-3 py-1.5 kt-text-body text-left text-warm-700 dark:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-800" :data-test="`v2-more-${item.id}`" @click="openMore(item)"><span :class="item.icon" />{{ item.title || titleOf(item) }}</button>
    </div>

    <div class="kt-v2-float kt-v2-edge flex items-center gap-0.5 rounded-full border shadow-sm p-0.5">
      <template v-if="expanded">
        <button v-for="item in items" :key="item.id" class="kt-tap-around h-7 [@media(pointer:coarse)]:h-9 [@media(pointer:coarse)]:min-w-11 [@media(pointer:coarse)]:justify-center px-2 rounded-full flex items-center gap-1 kt-text-body hover:bg-warm-200/60 dark:hover:bg-warm-800" :class="isActive(item) ? 'text-iolite bg-iolite/10' : 'text-warm-600 dark:text-warm-300'" :title="item.title || titleOf(item)" :data-test="`v2-dock-${item.id}`" :data-control="{ screen: 'session.screen' }[item.id]" @click="pick(item)">
          <span :class="item.icon" /><span v-if="item.target === 'side'">{{ titleOf(item) }}</span
          ><span v-else class="font-mono">{{ item.label ?? item.count }}</span>
        </button>
        <button class="kt-tap-around h-7 [@media(pointer:coarse)]:h-9 [@media(pointer:coarse)]:min-w-11 [@media(pointer:coarse)]:justify-center px-2 rounded-full flex items-center kt-text-body hover:bg-warm-200/60 dark:hover:bg-warm-800" :class="moreOpen ? 'text-iolite' : 'text-warm-500'" :title="t('dock.more')" aria-haspopup="menu" :aria-expanded="moreOpen" ref="moreEl" data-test="v2-dock-more" @click="toggleMore"><span class="i-carbon-overflow-menu-horizontal" /></button>
        <button class="kt-tap-around h-7 w-7 [@media(pointer:coarse)]:h-9 [@media(pointer:coarse)]:w-11 rounded-full flex items-center justify-center text-warm-400 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('dock.collapse')" @click="setExpanded(false)"><span class="i-carbon-chevron-right" /></button>
      </template>
      <button v-else class="kt-tap-around h-7 [@media(pointer:coarse)]:h-9 [@media(pointer:coarse)]:min-w-11 [@media(pointer:coarse)]:justify-center px-2 rounded-full flex items-center gap-1.5 kt-text-body text-warm-500 hover:text-warm-800 dark:hover:text-warm-200" :title="t('dock.expand')" data-test="v2-dock-pill" @click="onPill">
        <span class="i-carbon-apps" />
        <span v-for="item in items" :key="item.id" :class="item.icon" class="text-warm-500" />
        <span v-if="total" class="font-mono">{{ total }}</span>
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref } from "vue"

import { useLayer } from "@/design/dom/useLayer"
import { useSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { dockItems, moreItems } from "@/features/session/model/sessionModel"
import { screensOf } from "@/state/sessions/members/creatures"
import { formatTokens } from "@/platform/cost/usage"
import { useLeftRunning } from "@/features/session/model/status/useLeftRunning"
import { useContextFill, useUsage } from "@/features/session/model/status/useUsage"
import { useSessionDrives } from "@/features/session/model/useSessionDrives"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { dockPanelList } from "@/ext/kinds/panels/dockPanels"
import { useAccessStore } from "@/platform/hosts/access"
import { getHybridPrefSync, setHybridPref } from "@/platform/prefs/uiPrefs"

/**
 * The dock: one small pill for everything optional in a session. Items
 * appear only while they have content; clicking one opens its floating
 * widget; "More" reaches the always-available tools and the extension
 * panels without a button of their own. It also keeps the
 * session's drives store live while the Chat tab is shown.
 */
const EXPANDED_KEY = "kt.v2.dock.expanded"
const ctx = useSessionV2()
const t = useV2T()
const access = useAccessStore()
const canvas = useSessionCanvas()
const { store: drives } = useSessionDrives(ctx, { poll: true, kept: true })
const { activeContext } = useContextFill(ctx)
const hasWindow = computed(() => !!activeContext.value?.maxContext)
// The button says the total only while the model's window is not known.
const { totalTokens } = useUsage(ctx, () => !hasWindow.value)
const rootEl = ref(null)

const expanded = ref(getHybridPrefSync(EXPANDED_KEY) !== "0")
const moreOpen = ref(false)
const moreEl = ref(null)
const menuEl = ref(null)
useLayer(menuEl, { close: () => (moreOpen.value = false), menu: true })
// The height between the dock and the top of the column: the menu scrolls where it needs more.
const room = ref(0)

const panels = computed(() => dockPanelList().map((panel) => ({ id: panel.key, icon: panel.icon, label: "", title: panel.label, target: "widget", button: panel.button })))
const extensionItems = computed(() => panels.value.filter((panel) => panel.button))
const left = useLeftRunning(ctx, { often: false })
const driveCount = computed(() => (drives.loaded ? drives.order.length : 0))
const screens = computed(() => (access.isOpen("screen") ? screensOf(ctx.instance.value).length : 0))
const titleOf = (item) => t(`${item.target === "side" ? "side" : "widget"}.${item.id}.title`)
const items = computed(() => [...builtinItems.value, ...extensionItems.value])
const builtinItems = computed(() =>
  dockItems({
    screens: screens.value,
    drives: driveCount.value,
    jobs: Object.keys(ctx.chat.runningJobs || {}).length + left.rows.value.length,
    artifacts: canvas.entries.value.length,
    usage: {
      tokens: totalTokens.value,
      label: hasWindow.value ? `${activeContext.value.pct}%` : formatTokens(totalTokens.value),
      title: hasWindow.value ? t("status.contextOf", { name: activeContext.value.name }) : t("status.sessionScope"),
    },
  }),
)
const more = computed(() => [...moreItems({ drives: driveCount.value, screens: screens.value }).filter((item) => access.isOpen(item.id)), ...panels.value.filter((panel) => !panel.button)])
const total = computed(() => builtinItems.value.reduce((sum, i) => sum + (i.count || 0), 0))

function isActive({ id, target }) {
  const side = ctx.side.value
  if (target === "side") return side?.kind === id
  return ctx.widget.value === id || (side?.kind === "widget" && side.payload?.id === id)
}

// The button of what stands beside the chat closes it, like the one of an open window.
function pick(item) {
  const { id, target } = item
  if (ctx.widget.value !== id && isActive(item)) ctx.closeSide()
  else if (target === "side") ctx.openSide(id)
  else ctx.openWidget(id)
}

function setExpanded(value) {
  expanded.value = value
  setHybridPref(EXPANDED_KEY, value ? "1" : "0")
  if (!value) {
    moreOpen.value = false
    ctx.closeWidget()
  }
}

// A widget opened while the dock is collapsed (e.g. from the composer's context ring) closes on the pill.
function onPill() {
  if (ctx.widget.value) ctx.closeWidget()
  else setExpanded(true)
}

function toggleMore() {
  const stack = rootEl.value.offsetParent
  room.value = Math.max(rootEl.value.offsetTop + (stack?.offsetTop || 0) - 16, 72)
  moreOpen.value = !moreOpen.value
}

function openMore(item) {
  // The menu goes; its button is where the focus returns to when the window closes.
  moreEl.value?.focus()
  moreOpen.value = false
  if (item.target === "side") ctx.openSide(item.id)
  else ctx.openWidget(item.id)
}

// Esc inside a field, a dialog or an Element Plus overlay belongs to that element, not the dock.
const OWNS_ESC = "input, textarea, select, [contenteditable='true'], [role='dialog'], .el-overlay, .el-popper"

function onKeydown(e) {
  if (e.key !== "Escape" || !ctx.widget.value || !ctx.focused.value) return
  if (e.target?.closest?.(OWNS_ESC) || ctx.addKind.value) return
  e.preventDefault()
  ctx.closeWidget()
}

function onPointerDown(e) {
  if (moreOpen.value && rootEl.value && !rootEl.value.contains(e.target)) moreOpen.value = false
}

function listen() {
  window.addEventListener("keydown", onKeydown, true)
  document.addEventListener("pointerdown", onPointerDown, true)
}
function unlisten() {
  window.removeEventListener("keydown", onKeydown, true)
  document.removeEventListener("pointerdown", onPointerDown, true)
}
onMounted(listen)
onActivated(listen)
onDeactivated(unlisten)
onBeforeUnmount(unlisten)
</script>
