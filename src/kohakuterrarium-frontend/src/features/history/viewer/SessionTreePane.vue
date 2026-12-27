<template>
  <div class="card h-full min-h-0 overflow-y-auto p-3 flex flex-col gap-2">
    <div class="kt-text-micro uppercase tracking-wider text-warm-400">{{ t("sessionViewer.tree.title") }}</div>

    <div v-if="detail.loadingTree && !detail.tree" class="text-secondary kt-text-caption">{{ t("common.loading") }}</div>

    <!-- Always render the tree shell — the focus node belongs even
         when there's no parent / fork / attached siblings to surround
         it. Hiding it on standalone sessions made the whole pane look
         empty / broken. -->
    <div v-else class="flex flex-col gap-1.5">
      <!-- Parent stub -->
      <div v-if="hasParent" class="flex flex-col gap-0.5">
        <div class="kt-text-micro uppercase tracking-wider text-warm-400">{{ t("sessionViewer.tree.parent") }}</div>
        <button class="text-left kt-text-body px-2 py-1 rounded hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-1.5 text-warm-700 dark:text-warm-300" :title="titleOf(parent)" data-test="tree-parent" @click="goTo(parent)">
          <div class="i-carbon-arrow-up text-warm-400" />
          <span class="truncate">{{ titleOf(parent) }}</span>
        </button>
      </div>

      <!-- Focus -->
      <div class="flex items-center gap-1.5 px-2 py-1 rounded bg-iolite/10 border border-iolite/30">
        <div class="w-1.5 h-1.5 rounded-full bg-iolite-mark shrink-0" />
        <span class="font-mono kt-text-caption text-iolite truncate" :title="detail.name" data-test="tree-focus">{{ displayName || focus.title || focus.label || focus.id }}</span>
      </div>

      <!-- The machines of a team, each with its creatures -->
      <div v-if="team.length" class="flex flex-col gap-0.5 ml-2" data-test="tree-team">
        <div v-for="part in team" :key="part.name" class="kt-text-body px-2 py-0.5 flex items-center gap-1.5 text-warm-700 dark:text-warm-300">
          <div class="shrink-0 text-warm-500" :class="part.state ? 'i-carbon-cloud-offline' : 'i-carbon-laptop'" />
          <span class="min-w-0">
            <span class="font-mono [overflow-wrap:anywhere]">{{ part.agents.map(detail.labelOf).join(", ") }}</span>
            <span class="text-warm-600 dark:text-warm-400"> · {{ machineName(part.node_id, t) }}</span>
          </span>
        </div>
      </div>

      <!-- Forked children -->
      <div v-if="children.length" class="flex flex-col gap-0.5 ml-2">
        <div class="kt-text-micro uppercase tracking-wider text-warm-400">{{ t("sessionViewer.tree.child") }}</div>
        <button v-for="c in children" :key="c.id" class="text-left kt-text-body px-2 py-1 rounded hover:bg-warm-200/60 dark:hover:bg-warm-800 flex flex-col gap-0.5 text-warm-700 dark:text-warm-300" :title="titleOf(c)" data-test="tree-child" @click="goTo(c)">
          <span class="truncate">{{ titleOf(c) }}</span>
          <span v-if="c.fork_turn != null" class="kt-text-micro text-warm-400">{{ t("sessionViewer.tree.atTurn", { n: c.fork_turn }) }}</span>
        </button>
      </div>

      <MergedSessions class="ml-2" />

      <!-- Attached agents (recursive — share the same store) -->
      <div v-if="attached.length" class="flex flex-col gap-0.5 ml-2">
        <div class="kt-text-micro uppercase tracking-wider text-warm-400">{{ t("sessionViewer.tree.attached") }}</div>
        <div v-for="a in attached" :key="a.id" class="kt-text-caption px-2 py-1 rounded flex items-center gap-1.5 text-warm-600 dark:text-warm-400 border-l border-dotted border-aquamarine/40">
          <div class="i-carbon-link text-aquamarine/70" />
          <span class="font-mono truncate">{{ a.role || a.label }}</span>
        </div>
      </div>

      <div v-if="detail.beside.length" class="flex flex-col gap-0.5 ml-2">
        <div class="kt-text-micro uppercase tracking-wider text-warm-400">{{ t("sessionViewer.tree.beside") }}</div>
        <button v-for="run in detail.beside" :key="run.id" class="text-left kt-text-caption px-2 py-1 rounded hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-1.5 text-warm-700 dark:text-warm-300" :title="run.label" data-test="tree-beside" @click="detail.showTrace(run.id)">
          <span class="i-carbon-flow-connection shrink-0 text-warm-500" />
          <span class="break-words min-w-0">{{ run.label }}</span>
        </button>
      </div>

      <!-- Hint when truly standalone (no parent/forks/attached) so
           the user knows the empty space below isn't a load failure. -->
      <div v-if="!hasParent && !children.length && !attached.length && !merged && !team.length" class="kt-text-micro text-warm-400 leading-relaxed mt-1">{{ t("sessionViewer.tree.standalone") }}</div>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { plainLine } from "@/state/message/plainText"
import MergedSessions from "@/features/history/viewer/MergedSessions.vue"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { useTabsStore } from "@/state/tabs/tabs"
import { machineName } from "@/state/machines/machineName"
import { useI18n } from "@/platform/i18n/i18n"

defineProps({ displayName: { type: String, default: "" } })

const { t } = useI18n()
const detail = useSessionDetailStore()
const tabs = useTabsStore()

const focus = computed(() => {
  const tree = detail.tree
  if (!tree || !tree.nodes) return { id: detail.name, label: detail.name }
  return tree.nodes.find((n) => n.is_focus) || { id: detail.name, label: detail.name }
})

const parent = computed(() => {
  const tree = detail.tree
  if (!tree || !tree.nodes) return null
  return tree.nodes.find((n) => n.is_parent_stub) || null
})

const hasParent = computed(() => parent.value !== null)

const children = computed(() => {
  const tree = detail.tree
  if (!tree || !tree.nodes) return []
  return tree.nodes.filter((n) => n.is_child_stub)
})

const merged = computed(() => detail.tree?.nodes?.some((n) => n.is_merged_stub))

const team = computed(() => (detail.parts.length > 1 ? detail.parts : []))

const attached = computed(() => {
  const tree = detail.tree
  if (!tree || !tree.nodes) return []
  return tree.nodes.filter((n) => n.type === "attached" && !n.plugin)
})

const titleOf = (node) => plainLine(node.title) || node.label || node.id

function goTo(node) {
  const name = node.name || node.id
  if (!name) return
  tabs.openTab({ kind: "session-viewer", id: `session:${name}`, name, config_name: titleOf(node) })
}
</script>
