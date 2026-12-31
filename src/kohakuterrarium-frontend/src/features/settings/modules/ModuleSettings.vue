<template>
  <div class="flex flex-col gap-4" data-test="module-settings">
    <div class="flex items-center gap-2 flex-wrap">
      <Segments :model-value="tab" :options="kinds" :disabled="busy" :label="t('settings.section.modules')" @update:model-value="(kind) => changeView(() => (tab = kind))" />
      <el-input v-if="tab !== 'servers'" :model-value="query" :disabled="busy" @update:model-value="changeView(() => (query = $event))" size="small" clearable class="!w-48 ml-auto tight:!w-full tight:order-last" :placeholder="t('settings.modules.filter')" :aria-label="t('settings.modules.filter')" />
      <button v-if="live && tab === 'tools'" type="button" class="inline-flex items-center gap-1 px-2 py-1 rounded-lg kt-text-body" :class="byOrigin ? 'bg-iolite/10 text-iolite dark:text-iolite-light' : 'text-warm-500'" :aria-pressed="byOrigin" :disabled="busy" data-test="group-by-origin" @click="changeView(() => (byOrigin = !byOrigin))"><span class="i-carbon-group-objects" aria-hidden="true" />{{ t("settings.modules.groupByOrigin") }}</button>
      <KButton size="sm" variant="ghost" icon="i-carbon-renew" :class="tab === 'servers' ? 'ml-auto' : 'tight:ml-auto'" :aria-label="t('settings.modules.refresh')" :disabled="busy" @click="load" />
    </div>
    <p v-if="live && tab === 'tools'" class="-mt-2 kt-text-caption text-warm-500 leading-relaxed" data-test="origin-hint">{{ t("settings.modules.originHint") }}</p>
    <p v-if="error" class="kt-text-body text-coral" role="alert">{{ t("settings.moduleForm.operationError") }}: {{ error }}</p>
    <p v-if="notice" class="kt-text-body text-amber-shadow dark:text-amber-light" role="status" data-test="toggle-warning">{{ notice }}</p>
    <CreatureServers v-if="tab === 'servers'" :session-id="sessionId" :creature-id="creatureId" :servers="servers" :busy="busy" :toggling="toggling" @toggle="toggle" @look="follow" />
    <p v-else-if="loading" class="kt-text-body text-warm-500">{{ t("settings.modules.loading") }}</p>
    <p v-else-if="!visible.length" class="kt-text-body text-warm-500">{{ t("settings.modules.empty") }}</p>
    <section v-for="section in sections" :key="section.id" :data-section="section.id">
      <h3 v-if="section.label" class="mb-2 flex items-center gap-2 kt-text-micro text-warm-500">
        <span v-if="section.origin" class="font-normal"><ToolOriginBadge :origin="section.origin" /></span>
        <span v-else>{{ section.label }}</span>
        <span class="font-normal tabular-nums">{{ countThere(section.items) }}</span>
      </h3>
      <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
        <div v-for="entry in moduleEntries(section.items)" :key="entry.key">
          <ModuleGroupHead v-if="entry.group" :entry="entry" class="px-4 pt-3 pb-1" />
          <HeldHead v-if="entry.held" :open="isOpen(entry)" :entry="entry" :modules="modules" :home="home" @update:open="changeView(() => (unfolded[entry.held] = $event))" />
          <div v-for="module in isOpen(entry) ? entry.modules : []" :key="keyOf(module)" :data-module="keyOf(module)" :class="(entry.group || entry.held) && 'pl-4'">
            <div class="flex items-center gap-3 px-4" :class="entry.group || entry.held ? 'py-2' : 'py-3'">
              <component :is="hasOptions(module) ? 'button' : 'div'" :type="hasOptions(module) ? 'button' : undefined" :disabled="hasOptions(module) ? busy : undefined" class="flex-1 min-w-0 text-left" :aria-expanded="hasOptions(module) ? selected === keyOf(module) : undefined" @click="hasOptions(module) && changeView(() => select(module))">
                <span class="kt-text-body" :class="[entry.group ? '' : 'font-mono', isOff(module) || entry.held ? 'text-warm-500' : 'text-warm-800 dark:text-warm-100']">{{ partName(module, t) }}</span>
                <span v-if="entry.group" class="ml-2 font-mono kt-text-caption text-warm-500">{{ module.name }}</span>
                <span v-if="module.type === 'native_tool'" class="ml-2 kt-text-caption text-warm-500">{{ t("settings.modules.native") }}</span>
                <span v-if="module.type === 'subagent' && byOrigin" class="ml-2 kt-text-caption text-warm-500">{{ t("settings.modules.subagent") }}</span>
                <span v-if="module.origin && !section.origin" class="ml-2"><ToolOriginBadge :origin="module.origin" /></span>
                <span v-if="isOff(module)" class="ml-2 kt-text-caption font-medium text-warm-500" data-test="off-label">{{ t("settings.modules.off") }}</span>
                <span v-if="descriptionOf(module)" :title="descriptionOf(module)" class="block kt-text-caption text-warm-500 mt-0.5">{{ descriptionOf(module) }}</span>
              </component>
              <el-switch v-if="module.type === 'plugin' || isTogglableTool(module, live)" :model-value="module.enabled" :loading="toggling === keyOf(module)" :disabled="busy" :aria-label="partName(module, t)" @change="toggle(module, $event)" />
              <span class="w-4 shrink-0" aria-hidden="true">
                <span v-if="hasOptions(module)" class="text-warm-500" :class="selected === keyOf(module) ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" />
              </span>
            </div>
            <PluginStanding v-if="module.standing && module.enabled" :module="module" :home="home" :everyone="!live" />
            <PluginGaps v-if="module.gaps?.length && module.enabled" :name="module.name" :gaps="module.gaps" />
            <div v-if="hasOptions(module) && selected === keyOf(module)" class="px-4 pb-4">
              <ModuleEditForm ref="editors" :name="module.name" :schema="module.schema" :values="editorValues" :disabled="busy" :presentation="presentationOf(module)" :submit-fn="submitter(module)" @applied="editorValues = $event.options" />
            </div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"

import { countThere, isListed, moduleEntries, partName } from "./moduleEntries"
import { moduleDescription, modulePresentation, moduleSearchText } from "./modulePresentation"
import { groupTools, isTogglableTool, originLabel } from "./toolOrigin"
import HeldHead from "./HeldHead.vue"
import ModuleGroupHead from "./ModuleGroupHead.vue"
import PluginGaps from "./PluginGaps.vue"
import PluginStanding from "./PluginStanding.vue"
import ToolOriginBadge from "./ToolOriginBadge.vue"

import CreatureServers from "@/features/settings/mcp/CreatureServers.vue"
import KButton from "@/design/ActionButton.vue"
import Segments from "@/design/choice/Segments.vue"
import ModuleEditForm from "@/features/settings/modules/ModuleEditForm.vue"
import { useSectionLoad } from "@/design/settings/useSectionLoad"
import { moduleAPI, moduleDefaultsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"
import { modulesKind } from "@/platform/ws/serverChanges/poller"

/**
 * Tools, plugins and MCP servers of one live creature (with `sessionId`) or the
 * global defaults for new sessions (without, no servers): origin badges, on/off
 * switches and per-module option editors.
 */
const props = defineProps({
  sessionId: { type: String, default: "" },
  creatureId: { type: String, default: "" },
  /** The machine the creature runs on. */
  home: { type: String, default: "_host" },
  /** `{ kind }`, the list somebody was led to: "tools", "plugins" or "servers"; null for none. */
  asked: { type: Object, default: null },
})

const { t, describe, locale } = useI18n()
const descriptionOf = (module) => moduleDescription(module, t, describe)
const presentationOf = (module) => (values) => modulePresentation(module, values, t, locale.value)
const sessionId = props.sessionId
const creatureId = props.creatureId
const live = Boolean(sessionId)
const editors = ref([])
const modules = ref([])
const tab = ref(props.asked?.kind || "tools")
const kinds = computed(() => ["tools", "plugins", ...(live ? ["servers"] : [])].map((id) => ({ id, label: t(`settings.modules.${id}`) })))
const query = ref("")
const byOrigin = ref(false)
const selected = ref(null)
/** The plugins whose held-back tools are shown, or folded away while something is looked for. */
const unfolded = ref({})
const editorValues = ref({})
const changingView = ref(false)
const loading = ref(false)
const error = ref("")
const notice = ref("")
const toggling = ref("")
let generation = 0
const busy = computed(() => loading.value || changingView.value || Boolean(toggling.value))

const hasOptions = (module) => Object.keys(module.schema || {}).length > 0
const keyOf = (module) => `${module.type}:${module.name}`
const isOff = (module) => module.type !== "plugin" && module.enabled === false
/** Tools that a plugin keeps back are folded, until somebody looks for one. */
const isOpen = (entry) => !entry.held || (unfolded.value[entry.held] ?? Boolean(query.value))
const tabOf = ({ type }) => ({ plugin: "plugins", mcp: "servers" })[type] || "tools"
const servers = computed(() => modules.value.filter((module) => module.type === "mcp"))
const visible = computed(() =>
  modules.value.filter((module) => {
    const text = `${moduleSearchText(module)} ${originLabel(module.origin)}`
    return tabOf(module) === tab.value && isListed(module, modules.value) && text.toLowerCase().includes(query.value.toLowerCase())
  }),
)
const sections = computed(() => {
  if (tab.value === "servers") return []
  if (tab.value === "plugins") return visible.value.length ? [{ id: "plugin", label: "", origin: null, items: visible.value }] : []
  return groupTools(visible.value, {
    byOrigin: byOrigin.value,
    labels: { tool: t("settings.modules.tools"), native_tool: t("settings.modules.nativeTools"), subagent: t("settings.modules.subagents") },
  })
})

function select(module) {
  selected.value = selected.value === keyOf(module) ? null : keyOf(module)
  editorValues.value = module.options
}

watch(
  () => props.asked,
  (asked) => {
    if (!asked?.kind) return
    const show = () => (tab.value = asked.kind)
    // A list that is still being read has no form with changes in it.
    if (busy.value) show()
    else void changeView(show)
  },
)

async function changeView(action) {
  if (busy.value) return
  changingView.value = true
  try {
    if ((await editors.value[0]?.flushSave()) !== false) action()
  } finally {
    changingView.value = false
  }
}

const listModules = () => (sessionId ? moduleAPI.list(sessionId, creatureId) : moduleDefaultsAPI.list())

/** What plugins say of themselves, and which tools they keep back, follows options and settings. */
async function renewSaid() {
  const fresh = await listModules().catch(() => [])
  for (const now of fresh) {
    const module = modules.value.find((one) => keyOf(one) === keyOf(now))
    if (module) Object.assign(module, { gaps: now.gaps, standing: now.standing, held_back_by: now.held_back_by })
  }
}

async function load() {
  if (busy.value) return
  const current = ++generation
  loading.value = true
  error.value = ""
  try {
    if ((await editors.value[0]?.flushSave()) === false) return
    const fresh = await listModules()
    if (current === generation) {
      modules.value = fresh
      editorValues.value = fresh.find((module) => keyOf(module) === selected.value)?.options || {}
    }
  } catch (err) {
    if (current === generation) error.value = err?.response?.data?.detail || err.message
  } finally {
    if (current === generation) loading.value = false
  }
}

function submitter(module) {
  const kind = module.type
  return async (name, values) => {
    const patch = sessionId && kind === "native_tool" ? { ...module.options, ...values } : values
    const result = await (sessionId ? moduleAPI.setOptions(sessionId, creatureId, kind, name, patch) : moduleDefaultsAPI.patch(kind, name, { values }))
    module.options = { ...module.options, ...values, ...result?.options }
    if (kind === "plugin") await renewSaid()
    return result
  }
}

async function toggle(module, enabled) {
  if (busy.value) return
  toggling.value = keyOf(module)
  error.value = ""
  notice.value = ""
  let failure = ""
  try {
    const result = sessionId ? await moduleAPI.toggle(sessionId, creatureId, module.type, module.name, enabled) : await moduleDefaultsAPI.patch(module.type, module.name, { enabled })
    module.enabled = result.enabled
    if (result.warning) notice.value = t("settings.modules.toggleWarning", { name: module.name, warning: result.warning })
  } catch (err) {
    failure = err?.response?.status === 404 ? t("settings.modules.toggleMissing", { name: module.name }) : err?.response?.data?.detail || err.message
  } finally {
    toggling.value = ""
  }
  if (live) await load()
  if (failure) error.value = failure
}

/** Take what somebody else set, without a word when nothing differs. */
async function follow() {
  if (busy.value || (await editors.value[0]?.flushSave()) === false) return
  const current = generation
  const fresh = await listModules().catch(() => null)
  if (!fresh || current !== generation || busy.value) return
  if (JSON.stringify(fresh) === JSON.stringify(modules.value)) return
  modules.value = fresh
  editorValues.value = fresh.find((module) => keyOf(module) === selected.value)?.options || {}
}

useSectionLoad(load, [])
useServerChanged(live ? [modulesKind(sessionId, creatureId)] : ["settings", "packages"], follow)
onBeforeUnmount(() => generation++)
</script>
