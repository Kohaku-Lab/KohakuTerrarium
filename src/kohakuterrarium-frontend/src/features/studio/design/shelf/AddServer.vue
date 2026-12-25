<template>
  <div class="kt-v2-line border-t pt-3 flex flex-col gap-3" data-test="design-server-new">
    <McpPaste :names="names" :save="paste" />
    <div class="flex items-center gap-2">
      <KButton variant="secondary" icon="i-carbon-edit" data-test="design-server-hand" @click="byHand">{{ t("studio.mcp.add") }}</KButton>
      <KButton variant="ghost" @click="$emit('close')">{{ t("common.cancel") }}</KButton>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import McpPaste from "@/features/settings/mcp/McpPaste.vue"
import KButton from "@/features/studio/common/KButton.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** Gives the creature an MCP server: from the lines its README has for other programs, or one that is filled in by hand. */
const emit = defineEmits(["close", "made"])

const { t } = useI18n()
const { creature, effective } = useDesign()
const names = computed(() => effective.value?.mcp_servers || [])

function put(servers) {
  const taken = new Set(servers.map((one) => one.name))
  creature.patch("mcp_servers", [...creature.mcpServers.filter((one) => !taken.has(one.name)), ...servers])
  emit("made", { kind: "servers", name: servers[0].name })
}

function paste(servers) {
  if (servers.length) put(servers)
}

function byHand() {
  let n = 1
  while (names.value.includes(`server-${n}`)) n += 1
  put([{ name: `server-${n}`, transport: "stdio", command: "npx" }])
}
</script>
