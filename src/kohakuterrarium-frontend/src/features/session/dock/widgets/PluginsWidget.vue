<template>
  <div class="h-full min-h-0 flex flex-col" data-test="v2-widget-plugins">
    <div v-if="!target" class="px-3 py-6 text-center kt-text-caption text-warm-400">{{ t("widget.focus.none", { what: t("widget.plugins.what") }) }}</div>
    <template v-else>
      <div class="shrink-0 flex items-center gap-2 px-3 py-1.5 kt-text-caption text-warm-500">
        <span class="i-carbon-bot" /><span class="font-medium truncate">{{ target }}</span>
        <span class="flex-1" />
        <span v-if="loading" class="i-carbon-circle-dash animate-spin" />
        <button class="i-carbon-renew hover:text-iolite" :title="t('set.refresh')" @click="load" />
      </div>
      <div v-if="away" class="px-3 py-1.5 kt-text-caption text-warm-500" role="status">{{ it("machine.away", { machine: away }) }}</div>
      <div v-else-if="error" class="px-3 py-1 kt-text-caption text-coral">{{ error }}</div>
      <div class="flex-1 min-h-0 overflow-y-auto pb-2">
        <div v-if="!groups.length && !loading && !away" class="px-3 py-4 text-center kt-text-caption text-warm-400">{{ t("widget.plugins.empty") }}</div>
        <section v-for="g in groups" :key="g.type" class="mt-1">
          <div class="px-3 py-1 kt-text-micro uppercase tracking-wider text-warm-400">{{ typeLabel(g.type) }} · {{ moduleEntries(g.items).filter((entry) => !entry.held).length }}</div>
          <div v-for="entry in moduleEntries(g.items)" :key="entry.key">
            <ModuleGroupHead v-if="entry.group" :entry="entry" narrow class="px-3 pt-1.5" />
            <HeldHead v-if="entry.held" v-model:open="unfolded[entry.held]" :entry="entry" :modules="modules" :home="home" narrow />
            <div v-for="m in entry.held && !unfolded[entry.held] ? [] : entry.modules" :key="`${m.type}:${m.name}`" class="flex items-center gap-2 px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800/60" :class="(entry.group || entry.held) && 'pl-6'">
              <div class="min-w-0 flex-1">
                <div class="kt-text-body text-warm-800 dark:text-warm-100 truncate" :class="entry.group ? '' : 'font-mono'">{{ partName(m, it) }}</div>
                <div v-if="m.enabled && standingText(m, it)" class="kt-text-caption text-warm-600 dark:text-warm-300" data-test="standing">{{ standingText(m, it) }}</div>
                <div v-if="descriptionOf(m)" class="kt-text-caption text-warm-500" :class="mode === 'side' ? '' : 'truncate'">{{ descriptionOf(m) }}</div>
              </div>
              <span v-if="m.priority != null" class="kt-text-micro text-warm-500 font-mono shrink-0">p{{ m.priority }}</span>
              <el-switch :aria-label="partName(m, it)" v-if="m.enabled === true || m.enabled === false" :model-value="m.enabled" size="small" :loading="toggling === `${m.type}:${m.name}`" @change="toggle(m)" />
            </div>
          </div>
        </section>
        <section v-if="ready && !away" class="mt-1 px-3">
          <div class="py-1 kt-text-micro uppercase tracking-wider text-warm-400">{{ typeLabel("mcp") }} · {{ servers.length }}</div>
          <CreatureServers :key="`${ctx.sessionId.value}:${target}`" narrow :session-id="ctx.sessionId.value" :creature-id="target" :servers="servers" :busy="Boolean(toggling)" :toggling="toggling" @toggle="toggle" @look="load" />
        </section>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { homeOf } from "@/state/sessions/members/creatures"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { focusedCreature, moduleGroups } from "@/features/session/model/widgets/widgetData"
import ModuleGroupHead from "@/features/settings/modules/ModuleGroupHead.vue"
import HeldHead from "@/features/settings/modules/HeldHead.vue"
import { isListed, moduleEntries, partName, standingText } from "@/features/settings/modules/moduleEntries"
import { moduleDescription } from "@/features/settings/modules/modulePresentation"
import CreatureServers from "@/features/settings/mcp/CreatureServers.vue"
import { moduleAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { modulesKind } from "@/platform/ws/serverChanges/poller"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** The focused creature's plugins, tools, triggers and MCP servers, with enable toggles where the module has one. */
defineProps({ mode: { type: String, default: "widget" } })

const ctx = useSessionV2()
const t = useV2T()
const { t: it, describe } = useI18n()
const descriptionOf = (module) => moduleDescription(module, it, describe)
const modules = ref([])
const loading = ref(false)
const error = ref("")
const toggling = ref("")
/** The plugins whose held-back tools are shown. */
const unfolded = ref({})
let loadGen = 0

// The machine that alone knows its modules, while it is away.
const away = computed(() => ctx.chat.machineAwayAt?.(tabKeyFor(target.value, ctx.chat._rootSourceName)) || "")
const target = computed(() => focusedCreature(ctx.instance.value, ctx.chat.activeTab, ctx.chat._rootSourceName))
const home = computed(() => homeOf(ctx.instance.value, target.value))
const groups = computed(() => moduleGroups(modules.value.filter((module) => module.type !== "mcp" && isListed(module, modules.value))))
const servers = computed(() => modules.value.filter((module) => module.type === "mcp"))
/** Whether the modules of this creature were read. */
const ready = ref(false)

function typeLabel(type) {
  const key = `widget.plugins.type.${type}`
  const label = t(key)
  return label === key ? type : label
}

async function load() {
  const sid = ctx.sessionId.value
  const creature = target.value
  const gen = ++loadGen
  if (!sid || !creature) {
    modules.value = []
    return
  }
  loading.value = true
  error.value = ""
  try {
    const fresh = await moduleAPI.list(sid, creature)
    if (gen !== loadGen) return
    modules.value = Array.isArray(fresh) ? fresh : []
    ready.value = true
  } catch (err) {
    if (gen === loadGen) error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    if (gen === loadGen) loading.value = false
  }
}

async function toggle(m, wanted = !m.enabled) {
  const key = `${m.type}:${m.name}`
  toggling.value = key
  error.value = ""
  const before = m.enabled
  m.enabled = wanted
  try {
    await moduleAPI.toggle(ctx.sessionId.value, target.value, m.type, m.name, wanted)
    await load()
  } catch (err) {
    m.enabled = before
    error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    toggling.value = ""
  }
}

watch(
  () => `${ctx.sessionId.value}::${target.value}::${away.value}`,
  () => {
    ready.value = false
    load()
  },
  { immediate: true },
)
useServerChanged(
  () => [modulesKind(ctx.sessionId.value, target.value)],
  () => toggling.value || load(),
)
</script>
