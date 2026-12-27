<template>
  <div>
    <section class="st-stage" :aria-label="row.name">
      <div class="st-course st-in">
        <div class="st-it"><PartTile icon="i-carbon-network-4" :name="row.name" :about="row.about" /></div>
      </div>
    </section>
    <div class="st-body">
      <section class="st-part" data-test="design-server">
        <PartHead icon="i-carbon-settings" :title="t('design.server.title')"><slot name="changed" /></PartHead>
        <label class="flex items-center gap-3 mb-3 kt-text-body">
          <el-switch :model-value="!row.off" :aria-label="t('design.server.on')" data-test="design-server-on" @change="setOn" />
          <span>{{ t("design.server.on") }}</span>
        </label>
        <div v-if="row.entry" class="grid grid-cols-2 tight:grid-cols-1 gap-3">
          <KField :label="t('studio.mcp.name')"><KInput :model-value="row.name" @change="rename($event.target.value)" /></KField>
          <KField :label="t('studio.mcp.transport')"><KSelect :model-value="transport" :options="transports" @update:model-value="patch('transport', $event)" /></KField>
          <template v-if="transport === 'stdio'">
            <KField :label="t('studio.mcp.command')"><KInput :model-value="row.entry.command || ''" :placeholder="t('studio.mcp.commandPlaceholder')" data-test="design-server-command" @update:model-value="patch('command', $event)" /></KField>
            <KField :label="t('studio.mcp.args')" :hint="t('studio.mcp.argsHint')"><KInput :model-value="argsText(row.entry.args)" :placeholder="t('studio.mcp.argsPlaceholder')" @update:model-value="patch('args', argsOf($event))" /></KField>
          </template>
          <KField v-else :label="t('studio.mcp.url')"><KInput :model-value="row.entry.url || ''" :placeholder="t('studio.mcp.urlPlaceholder')" @update:model-value="patch('url', $event)" /></KField>
        </div>
        <p v-else class="st-mute kt-text-body">{{ t(row.off ? "design.server.sharedOff" : "design.server.shared") }}</p>
      </section>
      <slot name="users" />
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { argsOf, argsText } from "@/features/settings/modules/commandArgs"
import { MCP_TRANSPORT_OPTIONS, transportChoice } from "@/features/settings/modules/mcpTransports"
import KField from "@/features/studio/common/KField.vue"
import KInput from "@/design/form/KInput.vue"
import KSelect from "@/design/form/KSelect.vue"
import PartHead from "@/features/studio/design/part/PartHead.vue"
import PartTile from "@/features/studio/design/stage/PartTile.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** An MCP server of the creature: whether it uses it, and how KT reaches it. */
const props = defineProps({ row: { type: Object, required: true } })

const { t } = useI18n()
const { creature, open } = useDesign()

const transport = computed(() => transportChoice(props.row.entry?.transport))
const transports = computed(() => MCP_TRANSPORT_OPTIONS.map(({ value, labelKey }) => ({ value, label: t(labelKey) })))

const change = (next) =>
  creature.patch(
    "mcp_servers",
    creature.mcpServers.map((one) => (one.name === props.row.name ? next(one) : one)),
  )

/** One that another place describes gets an entry with the switch alone, or loses it. */
function setOn(on) {
  if (props.row.entry) return change(({ enabled: _enabled, disabled: _disabled, ...one }) => (on ? one : { ...one, enabled: false }))
  const { name } = props.row
  const left = creature.mcpServers.filter((one) => one.name !== name)
  const next = left.length < creature.mcpServers.length ? left : [...left, { name, enabled: on }]
  creature.patch("mcp_servers", next.length ? next : undefined)
}

function patch(key, value) {
  const empty = value === "" || (Array.isArray(value) && !value.length)
  change((one) => {
    const next = { ...one, [key]: value }
    if (empty) delete next[key]
    return next
  })
}

function rename(to) {
  const name = to.trim()
  if (!name || name === props.row.name || creature.mcpServers.some((one) => one.name === name)) return
  change((one) => ({ ...one, name }))
  open({ kind: "servers", name })
}
</script>
