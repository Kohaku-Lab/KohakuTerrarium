<template>
  <SectionCard :title="t('studio.creature.modules.title')" :icon="kinds ? '' : 'i-carbon-plug'">
    <template #actions>
      <span class="kt-text-caption text-warm-500 tabular-nums">
        {{ totalCount }}
      </span>
    </template>

    <div v-if="!totalCount" class="kt-text-caption text-warm-500 italic px-1 py-2">
      {{ t("studio.creature.modules.empty", { add: t("raise.add") }) }}
    </div>
    <div v-else class="flex flex-col gap-0.5">
      <div v-for="entry in entries" :key="entry.key">
        <ModuleGroupHead v-if="entry.group" :entry="entry" class="px-2 pt-2 pb-1" />
        <ModuleSlotRow v-for="(slot, idx) in entry.modules" :key="`${slot.kind}:${slot.name}:${idx}`" :class="entry.group && 'ml-4'" :kind="slot.kind" :name="slot.name" :label="partName(slot, t)" :type="slot.type" :inherited="slot.inherited" :entry="entryFor(slot) || {}" :description="descriptionOf(slot)" :own="!!ownOf(slot)" @open="goStudio({ view: 'module', kind: `${slot.kind}s`, name: slot.name })" @remove="$emit('remove', slot.kind, slot.name)" @override="$emit('override', slot.kind, slot.name)" @patch="(key, value) => $emit('patchEntry', slot.kind, slot.name, key, value)" />
      </div>
    </div>
  </SectionCard>
</template>

<script setup>
import { computed } from "vue"

import ModuleGroupHead from "@/features/settings/modules/ModuleGroupHead.vue"
import { moduleEntries, partName } from "@/features/settings/modules/moduleEntries"
import { workspaceModules } from "@/features/studio/app/studioKinds"
import { goStudio } from "@/features/studio/app/useStudioRoute"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useI18n } from "@/platform/i18n/i18n"

import ModuleSlotRow from "./ModuleSlotRow.vue"
import { habitNow } from "@/features/studio/creature/habits"
import SectionCard from "./SectionCard.vue"

const { t, describe } = useI18n()
const catalog = useStudioCatalogStore()
const ws = useStudioWorkspaceStore()

const props = defineProps({
  tools: { type: Array, default: () => [] },
  subagents: { type: Array, default: () => [] },
  triggers: { type: Array, default: () => [] },
  plugins: { type: Array, default: () => [] },
  effective: { type: Object, default: null },
  /** Only these: some of "tool", "subagent", "trigger", "plugin". */
  kinds: { type: Array, default: null },
})

defineEmits(["remove", "patchEntry", "override"])

const slots = computed(() => {
  const ownToolNames = new Set(props.tools.map((t) => t.name))
  const wakers = new Set(props.effective?.wakers || [])
  const ownPlugins = new Set(props.plugins.map((p) => p.name))
  const ownSubs = new Set(props.subagents.map((s) => s.name))

  const out = []
  for (const t of props.tools) {
    if ((t.type || "builtin") === "trigger") continue
    out.push({
      kind: "tool",
      name: t.name,
      type: t.type || "builtin",
      inherited: false,
    })
  }
  for (const s of props.subagents) {
    out.push({
      kind: "subagent",
      name: s.name,
      type: s.type || "builtin",
      inherited: false,
    })
  }
  for (const t of props.tools) {
    if ((t.type || "builtin") !== "trigger") continue
    out.push({
      kind: "trigger",
      name: t.name,
      type: "trigger",
      inherited: false,
    })
  }
  for (const p of props.plugins) {
    if (!p?.name) continue
    out.push({
      kind: "plugin",
      name: p.name,
      type: p.type || (catalog.pluginByName(p.name) ? "builtin" : "custom"),
      inherited: false,
    })
  }

  const eff = props.effective
  if (eff) {
    for (const n of eff.tools || []) {
      if (!ownToolNames.has(n)) {
        out.push({ kind: wakers.has(n) ? "trigger" : "tool", name: n, type: "builtin", inherited: true })
      }
    }
    for (const n of eff.subagents || []) {
      if (!ownSubs.has(n)) {
        out.push({
          kind: "subagent",
          name: n,
          type: "builtin",
          inherited: true,
        })
      }
    }
    for (const n of eff.plugins || []) {
      if (!ownPlugins.has(n)) out.push({ kind: "plugin", name: n, type: "builtin", inherited: true })
    }
  }
  return props.kinds ? out.filter((slot) => props.kinds.includes(slot.kind)) : out
})

/** The slots with what their plugins say of the entry they are part of. */
const entries = computed(() =>
  moduleEntries(
    slots.value.map((slot) => {
      const { group, group_order, settings_at } = (slot.kind === "plugin" && !ownOf(slot) && catalog.pluginByName(slot.name)) || {}
      return { ...slot, group, group_order, settings_at }
    }),
  ),
)

const totalCount = computed(() => entries.value.length)

/** Resolve a slot back to the reactive entry in the draft config. */
function entryFor(slot) {
  if (slot.inherited) return null
  if (slot.kind === "tool") {
    return props.tools.find((t) => t.name === slot.name && (t.type || "builtin") !== "trigger")
  }
  if (slot.kind === "trigger") {
    return props.tools.find((t) => t.name === slot.name && (t.type || "builtin") === "trigger")
  }
  if (slot.kind === "subagent") {
    return props.subagents.find((s) => s.name === slot.name)
  }
  if (slot.kind === "plugin") {
    return props.plugins.find((p) => p.name === slot.name)
  }
  return null
}

/** The module of this workspace that the slot loads, when it is one. */
function ownOf(slot) {
  return workspaceModules(ws.summary).find((m) => m.kind === `${slot.kind}s` && m.name === slot.name)
}

function descriptionOf(slot) {
  const plugin = slot.kind === "plugin" && !ownOf(slot) && catalog.pluginByName(slot.name)
  if (plugin) return habitNow({ ...plugin, description: describe(plugin) }, (entryFor(slot) || {}).options || props.effective?.plugin_options?.[slot.name], t)
  const known = { tool: catalog.toolByName, subagent: catalog.subagentByName, trigger: catalog.triggerByName, plugin: catalog.pluginByName }[slot.kind]
  return ownOf(slot)?.description || (props.effective?.own_tools || []).find((one) => one.name === slot.name)?.description || describe(known?.(slot.name))
}
</script>
