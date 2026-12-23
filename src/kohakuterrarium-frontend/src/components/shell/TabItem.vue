<template>
  <div class="group h-8 flex items-center gap-1.5 pl-3 pr-1.5 text-xs border-r border-warm-200 dark:border-warm-700 cursor-pointer select-none shrink-0" :class="active ? 'bg-[var(--kt-shell-tab-active)] dark:bg-warm-950 text-warm-800 dark:text-warm-200 border-b-2 border-b-iolite' : 'text-warm-600 dark:text-warm-500 hover:bg-warm-300/40 dark:hover:bg-warm-800/40'" :draggable="!editingName" @pointerdown="blockEditingPointer" @click="activate" @mousedown.middle.prevent="onMiddleClick" @dragstart="onDragStart" @dragend="onDragEnd" @dragover.prevent @drop.stop.prevent="!editingName && $emit('drop', $event)" @contextmenu.prevent="onContextMenu">
    <span :class="[iconClass, isDashboard ? 'text-iolite' : '']" class="text-sm shrink-0" />
    <InlineName v-if="isSession" class="truncate max-w-32" :value="sessionLabel" :disabled="!sessionTitle.canRename.value" :rename="sessionTitle.rename" @editing="editingName = $event" />
    <span v-else class="truncate max-w-32">{{ label }}</span>
    <span v-if="tab.kind === 'inspector'">· {{ t("shell.tab.suffix.watch") }}</span>
    <span v-if="badge" class="text-xs font-bold" :title="badge === '!' ? 'pending attention' : 'completed attention'">{{ badge }}</span>
    <button class="i-carbon-renew ml-1 hover-only-action hover:text-iolite" :title="t('shell.tab.refreshTip')" @click.stop="onRefresh" />
    <button v-if="!isDashboard" :disabled="editingName" class="i-carbon-close hover-only-action hover:text-warm-700" :title="t('shell.tab.closeTab')" @click.stop="close" />
  </div>

  <TabContextMenu v-if="menuOpen" :tab="tab" :position="menuPos" :index="tabIndex" :total="totalTabs" @close="menuOpen = false" @refresh="onRefresh" @close-tab="$emit('close')" @close-left="closeLeft" @close-right="closeRight" @close-others="closeOthers" @close-all="closeAll" />
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import InlineName from "@/components/common/InlineName.vue"
import { useSessionTitle } from "@/composables/useSessionTitle"
import TabContextMenu from "@/components/shell/TabContextMenu.vue"
import { tabMenuItems } from "@/components/shell/tabMenu"
import { runActionMenuId } from "@/ext/actions"
import { nativeMenuSupported, showNativeMenu } from "@/utils/nativeMenu"
import { dragOutPosition, endedOutsideWindow, moveTabToWindow } from "@/composables/useDesktopPopout"
import { contextMenuAnchor } from "@/composables/useFloatingMenu"
import { useSplitDrag } from "@/composables/useSplitDrag"
import { extensionTabMeta } from "@/ext/registry"
import { attentionForScope, subscribeAttention } from "@/stores/attention"
import { useAttentionPrefs } from "@/stores/attentionPrefs"
import { useTabsStore } from "@/stores/tabs"
import { popoutWindowsSupported } from "@/utils/hostBridge"
import { useI18n } from "@/utils/i18n"

const { t } = useI18n()

const props = defineProps({
  tab: { type: Object, required: true },
  active: { type: Boolean, default: false },
  // When part of a tab-group, dragging emits the typed split-drag
  // payload so the tab can be moved/split across groups.
  groupId: { type: String, default: null },
})
const emit = defineEmits(["activate", "close", "drop"])

const tabs = useTabsStore()
const editingName = ref(false)
const isSession = computed(() => ["attach", "inspector", "session-viewer"].includes(props.tab.kind))
const sessionTitle = useSessionTitle({
  target: () => (isSession.value && props.tab.kind !== "session-viewer" ? props.tab.target : null),
  savedName: () => (props.tab.kind === "session-viewer" ? props.tab.name : null),
})
function blockEditingPointer(event) {
  if (!editingName.value || event.target?.closest?.("[data-test=inline-name-input]")) return
  event.preventDefault()
  event.stopPropagation()
}
function activate() {
  if (!editingName.value) emit("activate")
}
function close() {
  if (!editingName.value) emit("close")
}
const prefs = useAttentionPrefs()
const drag = useSplitDrag()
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
  if (props.tab.kind !== "attach") return ""
  const summary = attentionForScope(props.tab.target)
  if (summary.pending && prefs.state.inputRequiredBadge) return "!"
  if (summary.completed && prefs.state.completionBadge) return "●"
  return ""
})
const menuOpen = ref(false)
const menuPos = ref({ x: 0, y: 0 })

const isDashboard = computed(() => props.tab.id === "dashboard")
const tabIndex = computed(() => tabs.tabs.findIndex((t) => t.id === props.tab.id))
const totalTabs = computed(() => tabs.tabs.length)

function onDragStart(ev) {
  if (editingName.value) {
    ev.preventDefault()
    return
  }
  if (props.groupId) {
    // Group member → typed payload (sets text/plain too) so the tab
    // can be moved or split across macro tab-groups.
    drag.onTabDragStart(ev, props.groupId, props.tab.id)
    return
  }
  ev.dataTransfer.effectAllowed = "move"
  ev.dataTransfer.setData("text/plain", props.tab.id)
}

function onDragEnd(ev) {
  drag.onTabDragEnd()
  if (editingName.value) return
  if (props.tab.kind !== "attach" || !popoutWindowsSupported() || !endedOutsideWindow(ev)) return
  void moveTabToWindow(props.tab, dragOutPosition(ev))
}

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
      "studio-editor": "i-carbon-tool-box",
      catalog: "i-carbon-catalog",
      extensions: "i-carbon-catalog",
      settings: "i-carbon-settings",
      "code-editor": "i-carbon-code",
      graph: "i-carbon-network-3",
    })[props.tab.kind] ??
    extensionTabMeta(props.tab.kind)?.icon ??
    "i-carbon-circle-outline",
)

const sessionLabel = computed(() => {
  if (sessionTitle.label.value) return sessionTitle.label.value
  if (props.tab.kind === "session-viewer") return props.tab.config_name || props.tab.name || "session"
  return props.tab.config_name ?? props.tab.target ?? (props.tab.kind === "inspector" ? "agent" : "attach")
})
const label = computed(() => {
  // Tab labels mix UI chrome ("Dashboard", "Catalog", section
  // suffixes like "watch" / "creature") with user data (config_name,
  // session name, entity slug). The chrome bits go through i18n; the
  // user data stays raw because translating "alice" makes no sense.
  const tab = props.tab
  switch (tab.kind) {
    case "dashboard":
      return t("lab.rail.lab")
    case "attach":
      return tab.config_name ?? tab.target ?? "attach"
    case "inspector":
      return `${tab.config_name ?? tab.target ?? "agent"} · ${t("shell.tab.suffix.watch")}`
    case "session-viewer":
      return tab.config_name || tab.name || "session"
    case "saved-sessions":
      return t("lab.history.title")
    case "studio-editor":
      if (tab.entityKind === "creature") return `${tab.entity} · ${t("shell.tab.suffix.creature")}`
      if (tab.entityKind === "module") return `${tab.entity} · ${t("shell.tab.suffix.module")}`
      if (tab.entityKind === "workspace") return `${tab.workspace} · ${t("shell.tab.suffix.workspace")}`
      return t("shell.quick.studio")
    case "catalog":
    case "extensions":
      return t("lab.library.title")
    case "settings":
      return t("shell.quick.settings")
    case "stats":
      return t("shell.stats.title")
    case "code-editor":
      return tab.slug ?? "editor"
    case "graph":
      return tab.config_name ? `${tab.config_name} · ${t("graph.tab.suffix")}` : t("graph.tab.title")
    default:
      return extensionTabMeta(tab.kind)?.label ?? tab.label ?? tab.kind
  }
})
</script>
