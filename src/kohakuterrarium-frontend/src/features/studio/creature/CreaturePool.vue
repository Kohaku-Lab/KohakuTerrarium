<template>
  <ItemPool :title="described ? '' : t('studio.creature.pool.title')" :searchable="!few" :search-value="search" @update:search-value="search = $event">
    <div v-if="catalog.loading && !catalog.loaded" class="px-3 py-4 kt-text-caption text-warm-500">
      {{ t("studio.common.loading") }}
    </div>
    <div v-else-if="catalog.error" class="px-3 py-4 kt-text-caption text-coral">
      {{ catalog.error.message || t("studio.common.error") }}
    </div>
    <div v-else class="flex flex-col py-1">
      <PoolGroup v-if="!few || ownModules.length" :title="t('studioApp.pool.workspace')" :count="ownModules.length" :expanded="expanded.workspace" data-test="pool-workspace" @toggle="expanded.workspace = !expanded.workspace">
        <PoolItem :described="described" v-for="m in ownModules" :key="`${m.kind}/${m.name}`" :label="m.name" :description="m.description || t(`studioApp.kind.${m.kind}.noun`)" :wired="(m.users || []).includes(creature.name)" :icon="kindMeta(m.kind).icon" source="workspace" :data-test="`pool-own-${m.kind}-${m.name}`" @click="toggleOwn(m)" />
        <button type="button" class="w-full px-5 py-1.5 flex items-center gap-2 text-left kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/5" data-test="pool-make-own" @click="makeOwn"><span class="i-carbon-add" />{{ t("studioApp.pool.own") }}</button>
      </PoolGroup>
      <PoolGroup v-for="g in groups" :key="g.key" :title="g.label" :count="moduleEntries(g.items).length" :empty-hint="g.emptyHint" :expanded="expanded[g.key]" @toggle="expanded[g.key] = !expanded[g.key]">
        <template v-for="entry in moduleEntries(g.items)" :key="entry.key">
          <ModuleGroupHead v-if="entry.group" :entry="entry" class="px-3 pt-2 pb-1" />
          <PoolItem :described="described" v-for="item in entry.modules" :key="item.name" :class="entry.group && 'pl-7'" :label="partName(item, t)" :plain="!!entry.group" :description="describe(item)" :wired="g.wired.has(item.name)" :icon="g.itemIcon" :source="item.source" @click="onClick(g.key, item)" />
        </template>
      </PoolGroup>
    </div>
  </ItemPool>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from "vue"
import { ElMessage } from "element-plus"

import ModuleGroupHead from "@/features/settings/modules/ModuleGroupHead.vue"
import { groupAbout, groupName, moduleEntries, partName } from "@/features/settings/modules/moduleEntries"
import { kindMeta, workspaceModules } from "@/features/studio/app/studioKinds"
import { goStudio } from "@/features/studio/app/useStudioRoute"
import ItemPool from "@/features/studio/frame/ItemPool.vue"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { moduleAPI } from "@/features/studio/api/api"
import { useI18n } from "@/platform/i18n/i18n"

import { habitNow } from "@/features/studio/creature/habits"
import PoolGroup from "./PoolGroup.vue"
import PoolItem from "./PoolItem.vue"

const props = defineProps({
  /** Only these: some of "tools", "subagents", "triggers", "plugins". */
  kinds: { type: Array, default: null },
  /** Each with what it does beside its name. */
  described: Boolean,
})

/** The kinds a creature may set for itself are a handful. */
const few = computed(() => props.kinds?.join() === "triggers")

const { t, describe } = useI18n()
const catalog = useStudioCatalogStore()
const creature = useStudioCreatureStore()
const ws = useStudioWorkspaceStore()

const search = ref("")

const expanded = reactive({
  workspace: true,
  tools: true,
  subagents: true,
  triggers: true,
  plugins: true,
})

onMounted(() => catalog.fetchAll())

const ownModules = computed(() => filter(workspaceModules(ws.summary)).filter((m) => !props.kinds || props.kinds.includes(m.kind)))

/** Make a module for this creature; the page changes, so its edits are saved first. */
function makeOwn() {
  if (creature.dirty) ElMessage.warning(t("studioApp.pool.saveFirst"))
  else goStudio({ view: "new", into: creature.name })
}

/**
 * A workspace module is plugged in on disk (any kind, I/O included), so the
 * creature must have no unsaved edits; it is reloaded afterwards.
 */
async function toggleOwn(m) {
  if (creature.dirty) {
    ElMessage.warning(t("studioApp.pool.saveFirst"))
    return
  }
  const plugged = (m.users || []).includes(creature.name)
  try {
    if (plugged) await moduleAPI.unplug(m.kind, m.name, [creature.name])
    else await moduleAPI.plug(m.kind, m.name, [creature.name])
    await Promise.all([ws.refresh(), creature.load(creature.name)])
  } catch (err) {
    ElMessage.error(err?.message || String(err))
  }
}

const wiredTools = computed(() => new Set(creature.tools.filter((t) => (t.type || "builtin") !== "trigger").map((t) => t.name)))
const wiredSubagents = computed(() => new Set(creature.subagents.map((s) => s.name)))
const wiredTriggers = computed(() => new Set(creature.tools.filter((t) => (t.type || "builtin") === "trigger").map((t) => t.name)))
const wiredPlugins = computed(() => new Set((creature.plugins || []).map((p) => p.name)))

function filter(list) {
  const q = search.value.trim().toLowerCase()
  if (!q) return list
  const said = (x) => [x.name, describe(x), ...(x.group ? [groupName(x.group, t), groupAbout(x.group, t), partName(x, t)] : [])]
  return list.filter((x) => said(x).join(" ").toLowerCase().includes(q))
}

const groups = computed(() => all.value.filter((group) => !props.kinds || props.kinds.includes(group.key)))
const all = computed(() => [
  {
    key: "tools",
    label: t("studio.module.kinds.tools"),
    items: filter(catalog.tools),
    wired: wiredTools.value,
    emptyHint: t("studio.creature.pool.noTools"),
    itemIcon: "i-carbon-tool-kit",
  },
  {
    key: "subagents",
    label: t("studio.module.kinds.subagents"),
    items: filter(catalog.subagents),
    wired: wiredSubagents.value,
    emptyHint: t("studio.creature.pool.noSubagents"),
    itemIcon: "i-carbon-bot",
  },
  {
    key: "triggers",
    label: t("studio.module.kinds.triggers"),
    items: filter(catalog.triggers),
    wired: wiredTriggers.value,
    emptyHint: t("studio.creature.pool.noTriggers"),
    itemIcon: "i-carbon-alarm",
  },
  {
    key: "plugins",
    label: t("studio.module.kinds.plugins"),
    items: filter(catalog.plugins.map((one) => ({ ...one, description: habitNow({ ...one, description: describe(one) }, null, t), description_i18n: null }))),
    wired: wiredPlugins.value,
    emptyHint: t("studio.creature.pool.noPlugins"),
    itemIcon: "i-carbon-plug",
  },
])

/** Pool groups use plural kinds (``tools``/``subagents``/…) but
 *  ``creature.toggleModule`` wants the singular ("tool", …). */
function normalizeKind(poolKind) {
  switch (poolKind) {
    case "tools":
      return "tool"
    case "subagents":
      return "subagent"
    case "triggers":
      return "trigger"
    case "plugins":
      return "plugin"
    default:
      return poolKind
  }
}

/** Build the extra fields that get merged into a new config entry.
 *
 *  - Builtins: just ``{name, type}`` — the framework resolves the rest.
 *  - Workspace / package entries: include ``module`` + ``class`` so
 *    the creature can find the code without relying on discovery.
 */
function entryExtraFor(item) {
  const extra = {}
  if (item.source && item.source !== "builtin") {
    if (item.module) extra.module = item.module
    if (item.class_name) extra.class = item.class_name
  }
  return extra
}

function onClick(kind, item) {
  const storeKind = normalizeKind(kind)
  // Force the entry type to match the catalog source. For non-builtins
  // pass the resolved module + class so the creature YAML is complete
  // without the user hunting through docs.
  let entryType
  if (item.source === "builtin") {
    // Triggers use ``type: trigger``; everything else ``builtin``.
    entryType = storeKind === "trigger" ? "trigger" : "builtin"
  } else {
    entryType = item.type || "package"
  }
  creature.toggleModule(storeKind, item.name, {
    ...entryExtraFor(item),
    // Override the default entryType for non-builtin sources.
    ...(item.source !== "builtin" ? { type: entryType } : {}),
  })
}
</script>
