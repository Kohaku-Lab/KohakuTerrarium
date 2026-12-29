<template>
  <div class="group h-8 [@media(pointer:coarse)]:h-11 flex items-center gap-1.5 pl-3 pr-1.5 kt-text-body border-r border-warm-200 dark:border-warm-700 cursor-pointer select-none shrink-0" :class="active ? 'bg-[var(--kt-shell-tab-active)] dark:bg-warm-950 text-warm-800 dark:text-warm-200 border-b-2 border-b-iolite' : 'text-warm-600 dark:text-warm-500 hover:bg-warm-300/40 dark:hover:bg-warm-800/40'" :data-tab-id="tab.id" :style="tabStyle" @pointerdown="onPointerDown" @pointermove="hold.onPointerMove" @pointerup="hold.onPointerUp" @pointercancel="hold.onPointerCancel" @click="activate" @mousedown.middle.prevent="onMiddleClick" @contextmenu.prevent="onContextMenu">
    <div ref="tabEl" role="tab" class="kt-tab-name h-full min-w-0 flex items-center gap-1.5" :tabindex="active ? 0 : -1" :aria-selected="active" @keydown.self="onTabKey">
      <GemIcon v-if="gemTab" :tab-id="gemTab" class="-mx-0.5 shrink-0" />
      <LookPair v-else-if="faces.length" :creatures="faces" class="-mx-0.5" />
      <span v-else :class="[iconClass, isDashboard ? 'text-iolite' : '']" class="kt-text-body shrink-0" />
      <InlineName v-if="isSession" class="truncate max-w-32" :title="sessionLabel" :value="sessionLabel" :disabled="!sessionTitle.canRename.value" :rename="sessionTitle.rename" @editing="editingName = $event" />
      <span v-else class="truncate max-w-32">{{ label }}</span>
      <span v-if="tab.kind === 'inspector'">· {{ t("shell.tab.suffix.watch") }}</span>
      <span v-else-if="talksToGem">· {{ t("shell.tab.suffix.talk") }}</span>
      <span v-if="badge === 'asks'" class="kt-text-body shrink-0" :class="ASKS_SIGN" role="img" :title="t('shell.tab.waiting')" :aria-label="t('shell.tab.waiting')" data-test="tab-asks" />
      <span v-else-if="badge" class="kt-text-body font-bold" role="img" :title="t('shell.tab.finished')">●</span>
    </div>
    <span class="shrink-0 flex items-center gap-1.5 ml-1 [@media(pointer:coarse)]:gap-7 [@media(pointer:coarse)]:mx-3" :class="isDashboard && !active ? '[@media(pointer:coarse)]:hidden' : ''">
      <button class="i-carbon-renew hover-only-action hover:text-iolite" :class="active ? '' : '[@media(pointer:coarse)]:hidden'" :tabindex="active ? 0 : -1" :title="t('shell.tab.refreshTip')" :aria-label="`${t('shell.tab.refreshTip')}: ${heardAs}`" @click.stop="onRefresh" />
      <button v-if="!isDashboard" :disabled="editingName" :tabindex="active ? 0 : -1" class="i-carbon-close hover-only-action hover:text-warm-700" :title="t('shell.tab.closeTab')" :aria-label="`${t('shell.tab.closeTab')}: ${heardAs}`" @click.stop="close" />
    </span>
  </div>

  <TabContextMenu v-if="menuOpen" :tab="tab" :name="heardAs" :position="menuPos" :index="tabIndex" :total="totalTabs" @close="menuOpen = false" @refresh="onRefresh" @close-tab="$emit('close')" @close-left="closeLeft" @close-right="closeRight" @close-others="closeOthers" @close-all="closeAll" />
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue"

import LookPair from "@/features/looks/figure/LookPair.vue"
import { facesShown } from "@/features/looks/store/shown"
import { useConversationsStore } from "@/state/sessions/conversations"
import { ASKS_SIGN } from "@/design/signs"
import InlineName from "@/design/InlineName.vue"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import TabContextMenu from "@/features/shell/tabs/strip/TabContextMenu.vue"
import { tabMenuItems } from "@/features/shell/tabs/strip/tabMenu"
import { tabTitle } from "@/features/shell/tabs/kinds/tabTitle"
import { runActionMenuId } from "@/ext/kinds/actions/actions"
import { nativeMenuSupported, showNativeMenu } from "@/platform/desktop/nativeMenu"
import { moveTabToWindow } from "@/features/shell/popout/useDesktopPopout"
import { contextMenuAnchor } from "@/design/menu/useFloatingMenu"
import { useSplitDrag } from "@/features/shell/tabs/strip/useSplitDrag"
import { extensionTabMeta } from "@/ext/host/registry"
import { GemIcon } from "@/features/gems/lazy"
import { attentionForScope, subscribeAttention } from "@/state/attention/attention"
import { useAttentionPrefs } from "@/state/attention/attentionPrefs"
import { useTabsStore } from "@/state/tabs/tabs"
import { asksOf } from "@/state/waiting/asks"
import { useWaiting } from "@/features/waiting/useWaiting"
import { popoutWindowsSupported } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"
import { useLongPress } from "@/platform/navigation/useLongPress"

const { t } = useI18n()

const props = defineProps({
  tab: { type: Object, required: true },
  active: { type: Boolean, default: false },
  // When part of a tab-group, dragging emits the typed split-drag
  // payload so the tab can be moved/split across groups.
  groupId: { type: String, default: null },
  // Horizontal slide while a tab drag hovers this strip; hidden while itself dragged.
  shift: { type: Number, default: 0 },
  dragging: { type: Boolean, default: false },
})
const emit = defineEmits(["activate", "close"])

const tabs = useTabsStore()
const editingName = ref(false)
const tabEl = ref(null)
const isSession = computed(() => ["attach", "inspector", "session-viewer"].includes(props.tab.kind))
const sessionTitle = useSessionTitle({
  target: () => (isSession.value && props.tab.kind !== "session-viewer" ? props.tab.target : null),
  savedName: () => (props.tab.kind === "session-viewer" ? props.tab.name : null),
  given: () => [props.tab.config_name],
})
// The chat with a Gem carries its head like the page of it.
const talksToGem = computed(() => isSession.value && sessionTitle.keptBy.value?.kind === "gem")
const gemTab = computed(() => (props.tab.kind === "gem" ? props.tab.id : talksToGem.value ? `gem:${sessionTitle.keptBy.value.id}` : ""))
// The chat of a session shows who is in it.
const faces = computed(() => {
  if (props.tab.kind !== "attach" || !facesShown.value) return []
  const row = useConversationsStore().rows.find((one) => one.runtime_id === props.tab.target)
  return (row?.creatures || []).filter((one) => one.look)
})
function blockEditingPointer(event) {
  if (!editingName.value || event.target?.closest?.("[data-test=inline-name-input]")) return
  event.preventDefault()
  event.stopPropagation()
}
function activate() {
  if (editingName.value) return
  if (drag.consumeClick() || held) return
  emit("activate")
}
function close() {
  if (!editingName.value) emit("close")
}
/** The keys on the tab itself: Enter opens it, Delete closes it and goes to the one shown then. */
async function onTabKey(event) {
  if (event.ctrlKey || event.altKey || event.metaKey) return
  const opens = event.key === "Enter" || event.key === " "
  if (!opens && (event.key !== "Delete" || isDashboard.value)) return
  event.preventDefault()
  if (opens) return emit("activate")
  const strip = tabEl.value.closest('[role="tablist"]')
  close()
  await nextTick()
  strip?.querySelector('[role="tab"][aria-selected="true"]')?.focus()
}
// A held finger is the right-click of a touch screen; the click that ends it opens nothing.
let held = false
const hold = useLongPress((event) => {
  held = true
  if (!props.dragging) void onContextMenu(event)
})
function onPointerDown(event) {
  held = false
  if (event.pointerType === "touch") hold.onPointerDown(event)
  if (editingName.value) {
    blockEditingPointer(event)
    return
  }
  drag.onTabPointerDown(event, props.groupId, props.tab.id, {
    title: isSession.value ? sessionLabel.value : label.value,
    icon: iconClass.value,
    active: props.active,
    scope: props.tab.kind === "attach" ? props.tab.target : null,
  })
}
const prefs = useAttentionPrefs()
const waiting = useWaiting()
const drag = useSplitDrag()
const tabStyle = computed(() => {
  const style = {}
  if (!drag.settling.value) style.transition = "transform 150ms"
  if (props.shift) style.transform = `translateX(${props.shift}px)`
  if (props.dragging) style.visibility = "hidden"
  return style
})
const attentionTick = ref(0)
let stopAttention

onMounted(() => {
  stopAttention = subscribeAttention(() => {
    attentionTick.value += 1
  })
})
onBeforeUnmount(() => stopAttention?.())

const badge = computed(() => {
  attentionTick.value
  if (!["attach", "gem"].includes(props.tab.kind) || !props.tab.target) return ""
  const summary = attentionForScope(props.tab.target)
  // The page follows a session once it was opened; of the others the server says who waits.
  if (asksOf(waiting.items.value, props.tab.target, props.tab.target).length && prefs.state.inputRequiredBadge) return "asks"
  if (summary.completed && prefs.state.completionBadge) return "done"
  return ""
})
const menuOpen = ref(false)
const menuPos = ref({ x: 0, y: 0 })

const isDashboard = computed(() => props.tab.id === "dashboard")
const tabIndex = computed(() => tabs.tabs.findIndex((t) => t.id === props.tab.id))
const totalTabs = computed(() => tabs.tabs.length)

function runMenuChoice(id) {
  const context = { id: props.tab.id, kind: props.tab.kind || "", label: props.tab.label || "" }
  switch (id) {
    case "refresh":
      return onRefresh()
    case "move":
      return void moveTabToWindow(props.tab)
    case "close":
      return emit("close")
    case "close-left":
      return closeLeft()
    case "close-right":
      return closeRight()
    case "close-others":
      return closeOthers()
    case "close-all":
      return closeAll()
    default:
      return void runActionMenuId(id, context)
  }
}

async function onContextMenu(ev) {
  if (editingName.value) return
  const position = contextMenuAnchor(ev)
  if (nativeMenuSupported()) {
    const items = tabMenuItems({
      tab: props.tab,
      index: tabIndex.value,
      total: totalTabs.value,
      canPopOut: props.tab.kind === "attach" && popoutWindowsSupported(),
      t,
    })
    if (await showNativeMenu(items, runMenuChoice)) return
  }
  menuPos.value = position
  menuOpen.value = true
}

function onMiddleClick() {
  if (editingName.value) return
  // Dashboard never closes. Other tabs use middle-click as a quick
  // close gesture (matches every browser tab strip).
  if (isDashboard.value) return
  emit("close")
}

function onRefresh() {
  tabs.refreshTab(props.tab.id)
}

function closeLeft() {
  tabs.closeLeft(props.tab.id)
}

function closeRight() {
  tabs.closeRight(props.tab.id)
}

function closeOthers() {
  tabs.closeOthers(props.tab.id)
}

function closeAll() {
  tabs.closeAll()
}

const iconClass = computed(
  () =>
    ({
      dashboard: "i-carbon-home",
      attach: "i-carbon-chat",
      inspector: "i-carbon-radar",
      "session-viewer": "i-carbon-recently-viewed",
      "saved-sessions": "i-carbon-recently-viewed",
      pearls: "i-carbon-paint-brush",
      pearl: "i-carbon-paint-brush",
      waiting: "i-carbon-help",
      "studio-editor": "i-carbon-tool-box",
      catalog: "i-carbon-catalog",
      extensions: "i-carbon-catalog",
      settings: "i-carbon-settings",
      admin: "i-carbon-user-admin",
      "code-editor": "i-carbon-code",
      graph: "i-carbon-network-3",
      gem: "i-carbon-gem",
      stats: "i-carbon-chart-bar",
      symbiont: "i-carbon-partnership",
    })[props.tab.kind] ??
    extensionTabMeta(props.tab.kind)?.icon ??
    "i-carbon-circle-outline",
)

const sessionLabel = computed(() => sessionTitle.name.value || "session")
const label = computed(() => tabTitle(props.tab, t))
const heardAs = computed(() => (isSession.value ? sessionLabel.value : label.value))
</script>
