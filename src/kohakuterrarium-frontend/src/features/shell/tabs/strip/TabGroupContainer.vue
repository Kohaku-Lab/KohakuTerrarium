<template>
  <!--
    The macro content area: a recursive split tree of tab-groups. A
    single-leaf tree (the default) renders exactly one strip + content,
    visually identical to the old flat shell — the split affordances
    (drag a tab to an edge, or the keyboard shortcuts below) are simply
    live the whole time, no flag.
  -->
  <main class="flex-1 flex flex-col overflow-hidden">
    <SplitTreeNode v-if="tabs.tabTree" :node="tabs.tabTree" :path="[]" :on-set-ratio="setRatio">
      <template #leaf="{ id }">
        <TabGroup :key="id" :group-id="id" />
      </template>
    </SplitTreeNode>
  </main>
</template>

<script setup>
import { onMounted, onUnmounted } from "vue"

import SplitTreeNode from "@/design/split/SplitTreeNode.vue"
import TabGroup from "@/features/shell/tabs/strip/TabGroup.vue"
import { useCloseKey } from "@/platform/keyboard/keys/closeKey"
import { useTabsStore } from "@/state/tabs/tabs"

const tabs = useTabsStore()

// Guarantee a tree exists even before persistence hydrates (the v-if
// also guards, but this avoids a blank first paint).
tabs._ensureTree()

function setRatio(path, ratio) {
  tabs.setTabGroupRatio(path, ratio)
}

// ── Keyboard (VS Code-style editor groups) ──
//
// Ctrl and a digit belong to the pages of a session that has the focus.
function sessionHasFocus() {
  const t = tabs.groupActiveTab(tabs.focusedGroupId)
  return t?.kind === "attach"
}

function onKey(ev) {
  const tag = ev.target?.tagName
  const editable = tag === "INPUT" || tag === "TEXTAREA" || ev.target?.isContentEditable
  if (editable) return
  if (!tabs.tabTree) return
  if (!ev.ctrlKey) return

  // Ctrl+\  → split focused group horizontally
  // Ctrl+Alt+\ → split vertically
  if (ev.key === "\\" && !ev.shiftKey) {
    if (!tabs.focusedGroupId) return
    ev.preventDefault()
    const direction = ev.altKey ? "vertical" : "horizontal"
    const active = tabs.tabGroups[tabs.focusedGroupId]?.activeId
    // Carry the active tab into the new group only when the group has
    // more than one tab (don't empty a single-tab group).
    const group = tabs.tabGroups[tabs.focusedGroupId]
    const moved = group && group.tabIds.length > 1 ? active : null
    tabs.splitTabGroup(tabs.focusedGroupId, direction, "after", moved, tabs.focusedGroupId)
    return
  }

  // Ctrl+Shift+W → close the focused group (only when >1 exists)
  if ((ev.key === "w" || ev.key === "W") && ev.shiftKey) {
    if (tabs.groupCount <= 1 || !tabs.focusedGroupId) return
    ev.preventDefault()
    tabs.removeTabGroup(tabs.focusedGroupId)
    return
  }

  // Ctrl+Tab / Ctrl+Shift+Tab → cycle focused group in tree order
  if (ev.key === "Tab") {
    if (tabs.groupCount < 2) return
    ev.preventDefault()
    cycleFocus(ev.shiftKey ? -1 : 1)
    return
  }

  // Ctrl+1..9 → focus the Nth group in tree order. Only claimed while the
  // tabs are split, so a single group leaves the keys to its session.
  if (!ev.altKey && !ev.shiftKey && /^[1-9]$/.test(ev.key)) {
    if (sessionHasFocus()) return
    const order = tabs.groupOrder()
    const idx = parseInt(ev.key, 10) - 1
    if (order.length >= 2 && idx >= 0 && idx < order.length) {
      ev.preventDefault()
      tabs.setFocusedGroup(order[idx])
    }
  }
}

function cycleFocus(dir) {
  const order = tabs.groupOrder()
  if (order.length < 2) return
  let idx = order.indexOf(tabs.focusedGroupId)
  if (idx < 0) idx = 0
  const next = (idx + dir + order.length) % order.length
  tabs.setFocusedGroup(order[next])
}

// Like the × of the active tab, which the Lab does not have. With nothing but the Lab the
// key is the system's: on a Mac it closes the window.
useCloseKey(() => {
  if (tabs.tabs.length <= 1 && tabs.groupCount <= 1) return false
  const tab = tabs.groupActiveTab(tabs.focusedGroupId)
  if (tab) tabs.closeTab(tab.id)
  else tabs.removeTabGroup(tabs.focusedGroupId)
})

// Capture phase: runs before the global shortcut handler, which skips keys
// that were already claimed.
onMounted(() => {
  globalThis.addEventListener?.("keydown", onKey, true)
})
onUnmounted(() => {
  globalThis.removeEventListener?.("keydown", onKey, true)
})
</script>
