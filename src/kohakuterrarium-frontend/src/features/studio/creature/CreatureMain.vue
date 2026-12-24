<template>
  <MainPanel>
    <template v-if="validationErrors.length" #header>
      <ValidationBanner class="max-w-3xl mx-auto max-h-40 overflow-y-auto" :errors="validationErrors" />
    </template>
    <div class="max-w-3xl mx-auto px-5 py-5 flex flex-col gap-4">
      <slot name="note" />
      <ValidationBanner v-if="validationWarnings.length" :errors="validationWarnings" warning />

      <IdentitySection :config="config" @patch="(path, value) => $emit('patch', path, value)" />

      <SystemPromptSection :file-name="config.system_prompt_file || ''" :prompt="systemPromptText" :effective="effective" :prompt-mode="promptMode" @edit="onPromptEdit" />

      <ModuleSlotList :tools="config.tools || []" :subagents="config.subagents || []" :triggers="config.triggers || []" :plugins="config.plugins || []" :effective="effective" @remove="(kind, name) => $emit('remove', kind, name)" @override="(kind, name) => $emit('override', kind, name)" @patch-entry="(kind, name, key, value) => $emit('patchEntry', kind, name, key, value)" />

      <FoldOut :title="t('studioApp.creature.more')" icon="i-carbon-settings-adjust" data-test="creature-more">
        <div class="flex flex-col gap-4">
          <EngineSection :config="config" @patch="(path, value) => $emit('patch', path, value)" />
          <McpPanel :servers="config.mcp_servers || []" @update="(servers) => $emit('patch', 'mcp_servers', servers)" />
          <HistorySearchPanel :history="config.history || {}" @patch="(subPath, value) => patchUnder('history', subPath, value)" />
          <CompactionPanel :compact="config.compact || null" @patch="(subPath, value) => patchUnder('compact', subPath, value)" />
        </div>
      </FoldOut>

      <div class="h-4" />
    </div>
  </MainPanel>
</template>

<script setup>
import { computed } from "vue"

import MainPanel from "@/features/studio/frame/MainPanel.vue"
import { useI18n } from "@/platform/i18n/i18n"

import CompactionPanel from "./CompactionPanel.vue"
import EngineSection from "./EngineSection.vue"
import FoldOut from "./FoldOut.vue"
import IdentitySection from "./IdentitySection.vue"
import McpPanel from "./McpPanel.vue"
import HistorySearchPanel from "./HistorySearchPanel.vue"
import ModuleSlotList from "./ModuleSlotList.vue"
import SystemPromptSection from "./SystemPromptSection.vue"
import ValidationBanner from "./ValidationBanner.vue"

const { t } = useI18n()

const props = defineProps({
  config: { type: Object, default: () => ({}) },
  prompts: { type: Object, default: () => ({}) },
  effective: { type: Object, default: null },
  validationErrors: { type: Array, default: () => [] },
  validationWarnings: { type: Array, default: () => [] },
})

const emit = defineEmits(["patch", "remove", "patchEntry", "prompt", "override"])

/** A prompt edit goes to the prompt file the config names, else to the inline prompt. */
function onPromptEdit(text) {
  const file = props.config.system_prompt_file
  if (file) emit("prompt", file, text)
  else emit("patch", "system_prompt", text)
}

const systemPromptText = computed(() => {
  const f = props.config.system_prompt_file
  if (f && props.prompts[f] != null) return props.prompts[f]
  return props.config.system_prompt || ""
})

const promptMode = computed(() => props.config.prompt_mode || "concat")

/** Prefix a sub-path emitted by a nested panel.
 *
 *   patchUnder("history", "embedding.provider", "auto")
 *   → emits ["patch", "history.embedding.provider", "auto"]
 *
 * Empty sub-path means "patch the prefix key itself" — so panels can
 * clear or replace their whole section with a single call.
 */
function patchUnder(prefix, subPath, value) {
  const path = subPath ? `${prefix}.${subPath}` : prefix
  emit("patch", path, value)
}
</script>
