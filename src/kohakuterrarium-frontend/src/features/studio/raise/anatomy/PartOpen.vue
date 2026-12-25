<template>
  <section class="h-full min-h-0 flex flex-col" :aria-label="part.title" :data-test="`raise-open-${part.id}`">
    <header class="kt-v2-line shrink-0 h-12 [@media(pointer:coarse)]:h-14 px-2 flex items-center gap-1 border-b">
      <button type="button" class="h-8 px-2 rounded-lg flex items-center gap-1.5 kt-text-body text-warm-600 dark:text-warm-300 hover:bg-iolite/10" data-test="raise-parts-back" @click="$emit('close')"><span class="i-carbon-arrow-left" />{{ t("raise.parts") }}</button>
      <span class="text-warm-400" aria-hidden="true">/</span>
      <h2 class="px-1 flex items-center gap-2 min-w-0 kt-text-body font-semibold text-warm-800 dark:text-warm-100">
        <span :class="part.icon" class="shrink-0 text-warm-500" /><span class="truncate">{{ part.title }}</span>
      </h2>
    </header>

    <div class="flex-1 min-h-0 overflow-y-auto px-4 sm:px-5 py-5 flex flex-col gap-6 [&>*]:shrink-0">
      <slot />
      <ValidationBanner v-if="store.validationErrors.length" :errors="store.validationErrors" />
      <ValidationBanner v-if="store.validationWarnings.length" :errors="store.validationWarnings" warning />

      <template v-if="part.id === 'who'">
        <IdentitySection plain :config="config" @patch="store.patch" />
        <SystemPromptSection :file-name="config.system_prompt_file || ''" :prompt="store.systemPromptText" :effective="store.effective" :prompt-mode="config.prompt_mode || 'concat'" @edit="editPrompt" />
        <EngineSection :only="['baseConfig', 'version']" :config="config" @patch="store.patch" />
      </template>

      <template v-else-if="part.id === 'thinks'">
        <KField :label="t('studioApp.create.model')"><ModelField :config="config" @patch="store.patch" /></KField>
        <EngineSection :only="['reasoning', 'temperature', 'toolFormat', 'maxMessages']" :config="config" @patch="store.patch" />
      </template>

      <template v-else-if="KINDS[part.id]">
        <WakingForm v-if="part.id === 'wakes'" :triggers="config.triggers || []" @update="store.patch('triggers', $event.length ? $event : undefined)" />
        <ModuleSlotList v-if="part.id !== 'wakes'" :kinds="KINDS[part.id].own" :tools="config.tools || []" :subagents="config.subagents || []" :triggers="config.triggers || []" :plugins="config.plugins || []" :effective="store.effective" @remove="store.removeModule" @override="(kind, name) => store.addModule(kind, name)" @patch-entry="store.patchEntry" />
        <McpPanel v-if="part.id === 'does'" :servers="config.mcp_servers || []" @update="(servers) => store.patch('mcp_servers', servers)" />
        <section>
          <h3 class="mb-2 kt-text-micro uppercase tracking-wider text-warm-500">{{ t(part.id === "wakes" ? "raise.wakes.canSet" : "raise.add") }}</h3>
          <div class="kt-v2-card overflow-hidden" :class="part.id === 'wakes' ? '' : 'h-112'"><CreaturePool :kinds="KINDS[part.id].pool" described /></div>
        </section>
      </template>

      <template v-else-if="part.id === 'remembers'">
        <SettingsGroup>
          <SettingsRow inline :title="t('raise.remembers.switch')" :hint="t('raise.remembers.switchHint')">
            <el-switch :model-value="config.memory?.enabled !== false && config.memory !== false" :aria-label="t('raise.remembers.switch')" data-test="raise-memory" @update:model-value="keepMemory" />
          </SettingsRow>
        </SettingsGroup>
        <CompactionPanel :compact="config.compact || null" @patch="(path, value) => patchUnder('compact', path, value)" />
        <HistorySearchPanel :history="config.history || {}" @patch="(path, value) => patchUnder('history', path, value)" />
      </template>

      <template v-else>
        <p v-if="!part.lines.length" class="kt-text-body text-warm-500">{{ part.empty }}</p>
        <div v-else class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
          <button v-for="line in part.lines" :key="line.label" type="button" class="w-full px-4 py-3 flex items-center gap-3 text-left hover:bg-iolite/5" :title="t('studioApp.run.hint')" :data-test="`raise-team-${line.label}`" @click="$emit('team', line.team)">
            <span class="flex-1 min-w-0 flex flex-col">
              <span class="kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ line.label }}</span>
              <span class="kt-text-caption text-warm-500">{{ line.text }}</span>
            </span>
            <span class="i-carbon-play shrink-0 text-warm-500" aria-hidden="true" />
          </button>
        </div>
      </template>
    </div>
  </section>
</template>

<script setup>
import { computed } from "vue"
import { ElSwitch } from "element-plus"

import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import KField from "@/features/studio/common/KField.vue"
import CompactionPanel from "@/features/studio/creature/folded/CompactionPanel.vue"
import CreaturePool from "@/features/studio/creature/pool/CreaturePool.vue"
import EngineSection from "@/features/studio/creature/main/EngineSection.vue"
import HistorySearchPanel from "@/features/studio/creature/folded/HistorySearchPanel.vue"
import IdentitySection from "@/features/studio/creature/main/IdentitySection.vue"
import McpPanel from "@/features/studio/creature/folded/McpPanel.vue"
import ModelField from "@/features/studio/creature/main/ModelField.vue"
import ModuleSlotList from "@/features/studio/creature/main/ModuleSlotList.vue"
import SystemPromptSection from "@/features/studio/creature/main/SystemPromptSection.vue"
import ValidationBanner from "@/features/studio/creature/main/ValidationBanner.vue"
import WakingForm from "@/features/studio/raise/anatomy/WakingForm.vue"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useI18n } from "@/platform/i18n/i18n"

/** One part of the loaded creature, to change by hand. Changes are a draft until they are saved. */
defineProps({
  /** One of what `describe()` tells. */
  part: { type: Object, required: true },
})
defineEmits(["close", "team"])

/** The kinds a part lists, and the kinds it offers. */
const KINDS = {
  does: { own: ["tool", "subagent"], pool: ["tools", "subagents"] },
  wakes: { own: ["trigger"], pool: ["triggers"] },
  habits: { own: ["plugin"], pool: ["plugins"] },
}

const { t } = useI18n()
const store = useStudioCreatureStore()
const config = computed(() => store.config)

function editPrompt(text) {
  const file = config.value.system_prompt_file
  if (file) store.setPromptFile(file, text)
  else store.patch("system_prompt", text)
}

function keepMemory(on) {
  // `memory: false` is the short form of the same.
  if (config.value.memory === false) store.patch("memory", undefined)
  store.patch("memory.enabled", on ? undefined : false)
}

/** A path inside the block `prefix`; without one the whole block. */
function patchUnder(prefix, path, value) {
  store.patch(path ? `${prefix}.${path}` : prefix, value)
}
</script>
