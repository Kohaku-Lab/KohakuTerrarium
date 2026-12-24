<template>
  <FoldOut :title="t('studio.creature.advanced.mcp')" icon="i-carbon-network-4" :count="listed.length">
    <div class="flex flex-col gap-2">
      <div v-for="(s, i) in listed" :key="i" class="rounded border border-warm-200 dark:border-warm-800 bg-warm-50 dark:bg-warm-950 p-3 flex flex-col gap-2">
        <div class="flex items-start gap-2">
          <KField :label="t('studio.mcp.name')" class="flex-1">
            <KInput :model-value="s.name || ''" :placeholder="t('studio.mcp.namePlaceholder')" @update:model-value="patchServer(i, 'name', $event)" />
          </KField>
          <KField :label="t('studio.mcp.transport')" class="w-40">
            <KSelect :model-value="transportChoice(s.transport)" :options="transportOptions" @update:model-value="patchServer(i, 'transport', $event)" />
          </KField>
          <button class="mt-5 w-6 h-6 inline-flex items-center justify-center rounded text-warm-500 hover:bg-coral/20 hover:text-coral" :title="t('studio.common.delete')" @click="removeServer(i)">
            <div class="i-carbon-trash-can kt-text-body" />
          </button>
        </div>

        <template v-if="transportChoice(s.transport) === 'stdio'">
          <KField :label="t('studio.mcp.command')">
            <KInput :model-value="s.command || ''" :placeholder="t('studio.mcp.commandPlaceholder')" @update:model-value="patchServer(i, 'command', $event)" />
          </KField>
          <KField :label="t('studio.mcp.args')" :hint="t('studio.mcp.argsHint')">
            <KInput :model-value="argsText(s.args)" :placeholder="t('studio.mcp.argsPlaceholder')" @update:model-value="patchServer(i, 'args', argsOf($event))" />
          </KField>
        </template>
        <KField v-else :label="t('studio.mcp.url')">
          <KInput :model-value="s.url || ''" :placeholder="t('studio.mcp.urlPlaceholder')" @update:model-value="patchServer(i, 'url', $event)" />
        </KField>
      </div>

      <McpPaste :names="names" :save="addServers" />
      <button class="px-3 py-2 rounded border border-dashed border-warm-300 dark:border-warm-700 kt-text-body text-warm-500 hover:border-iolite hover:text-iolite transition-colors flex items-center justify-center gap-1" @click="addServer">
        <div class="i-carbon-add kt-text-body" />
        {{ t("studio.mcp.add") }}
      </button>
    </div>
  </FoldOut>
</template>

<script setup>
import { computed } from "vue"

import KField from "@/features/studio/common/KField.vue"
import KInput from "@/features/studio/common/KInput.vue"
import KSelect from "@/features/studio/common/KSelect.vue"
import { useI18n } from "@/platform/i18n/i18n"
import McpPaste from "@/features/settings/mcp/McpPaste.vue"
import { argsOf, argsText } from "@/features/settings/modules/commandArgs"
import { MCP_TRANSPORT_OPTIONS, transportChoice } from "@/features/settings/modules/mcpTransports"

import FoldOut from "./FoldOut.vue"

const { t } = useI18n()

const props = defineProps({
  /** A list, or a mapping from names as other programs write it. */
  servers: { type: [Array, Object], default: () => [] },
})

const listed = computed(() => (Array.isArray(props.servers) ? props.servers : Object.entries(props.servers || {}).map(([name, server]) => ({ ...server, name }))))
const names = computed(() => listed.value.map((server) => server.name))

const emit = defineEmits(["update"])

const transportOptions = computed(() => MCP_TRANSPORT_OPTIONS.map(({ value, labelKey }) => ({ value, label: t(labelKey) })))

function clone(list) {
  return JSON.parse(JSON.stringify(list || []))
}

function patchServer(idx, key, value) {
  const list = clone(listed.value)
  if (!list[idx]) return
  if (value === undefined || value === "" || (Array.isArray(value) && !value.length)) {
    delete list[idx][key]
  } else {
    list[idx][key] = value
  }
  emit("update", list)
}

function removeServer(idx) {
  const list = clone(listed.value)
  list.splice(idx, 1)
  emit("update", list)
}

function addServers(added) {
  const taken = new Set(added.map((server) => server.name))
  emit("update", [...clone(listed.value).filter((server) => !taken.has(server.name)), ...added])
}

function addServer() {
  const list = clone(listed.value)
  list.push({ name: "", transport: "stdio", command: "" })
  emit("update", list)
}
</script>
