<template>
  <div class="h-full min-h-0 flex flex-col" data-test="raise-parts-side">
    <div v-if="store.error" class="h-full flex flex-col items-center justify-center gap-2 px-6">
      <span class="i-carbon-warning kt-text-h2 text-coral" />
      <p class="max-w-full kt-text-body text-coral whitespace-pre-line [overflow-wrap:anywhere]">{{ store.error.message || t("studio.common.error") }}</p>
      <div class="flex flex-wrap justify-center gap-2">
        <KButton v-if="store.error.code === UNREADABLE" variant="primary" data-test="parts-mend" :disabled="building" @click="$emit('mend', store.error.message)">{{ t("raise.talk.mend") }}</KButton>
        <KButton variant="ghost" @click="$emit('retry')">{{ t("common.retry") }}</KButton>
      </div>
    </div>
    <p v-else-if="!store.saved" class="h-full flex items-center justify-center kt-text-body text-warm-500">{{ t("studio.common.loading") }}</p>
    <template v-else>
      <RefusalLine v-if="store.refusal" :refusal="store.refusal" unsaved />
      <RunningNote v-else-if="saves" :creatures="[store.name]" :saves="saves" />
      <div v-if="differs" class="kt-v2-line shrink-0 px-4 py-2 border-b flex items-center gap-2 kt-text-caption text-warm-700 dark:text-warm-200" role="status" data-test="files-differ">
        <span class="flex-1 min-w-0">{{ t("raise.differs") }}</span>
        <button type="button" class="kt-tap-around shrink-0 text-iolite dark:text-iolite-light hover:underline" data-test="files-take" @click="$emit('take-files')">{{ t("raise.takeFiles") }}</button>
      </div>

      <PartOpen v-if="opened" class="flex-1 min-h-0" :part="opened" @close="$emit('open', '')" @team="$emit('run-team', $event)">
        <PartChange v-if="changes.has(opened.id)" :id="opened.id" :before="was.find((one) => one.id === opened.id)" :now="opened" :texts="changes.get(opened.id)" :busy="busy === opened.id" :disabled="building" @take-back="takeBack(opened.id)" />
        <WakeNow v-if="opened.id === 'wakes' && wakes.length" :wakes="wakes" :busy="waking" @wake="$emit('wake', $event)" />
      </PartOpen>
      <div v-else class="flex-1 min-h-0 overflow-y-auto">
        <PackageNote v-if="ws.summary?.package" :pkg="ws.summary.package" class="m-3">
          <KButton size="sm" variant="secondary" icon="i-carbon-copy" :disabled="copying || store.saving" data-test="creature-copy" @click="$emit('copy')">{{ t(copyTexts(ws.summary.package).button) }}</KButton>
        </PackageNote>
        <ValidationBanner v-if="store.validationErrors.length" class="m-3" :errors="store.validationErrors" />
        <PartsColumn :parts="parts" :unsaved="unsaved" :changes="changes" :before="was" :busy="busy" :building="building" @open="$emit('open', $event)" @take-back="takeBack">
          <template #wakes><WakeNow v-if="wakes.length" class="px-4 pb-3" :wakes="wakes" :busy="waking" @wake="$emit('wake', $event)" /></template>
        </PartsColumn>
        <slot />
      </div>

      <footer v-if="store.dirty" class="kt-v2-line shrink-0 px-4 py-2.5 flex items-center gap-2 border-t" data-test="raise-unsaved">
        <span class="flex-1 min-w-0 kt-text-caption text-warm-500 truncate">{{ t("studio.frame.unsaved") }}</span>
        <KButton variant="secondary" :disabled="store.saving" @click="$emit('discard')">{{ t("studio.frame.discard") }}</KButton>
        <KButton variant="primary" :icon="store.saving ? 'i-carbon-circle-dash animate-spin' : ''" :disabled="store.saving" title="Ctrl/Cmd-S" data-test="raise-save" @click="save()">{{ store.saving ? t("studio.frame.saving") : t("studio.frame.save") }}</KButton>
      </footer>
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import PackageNote from "@/features/catalog/PackageNote.vue"
import { copyTexts } from "@/features/catalog/packageCopy"
import KButton from "@/features/studio/common/KButton.vue"
import RefusalLine from "@/features/studio/common/RefusalLine.vue"
import RunningNote from "@/features/studio/common/RunningNote.vue"
import ValidationBanner from "@/features/studio/creature/main/ValidationBanner.vue"
import PartChange from "@/features/studio/raise/anatomy/PartChange.vue"
import PartOpen from "@/features/studio/raise/anatomy/PartOpen.vue"
import PartsColumn from "@/features/studio/raise/anatomy/PartsColumn.vue"
import WakeNow from "@/features/studio/raise/anatomy/WakeNow.vue"
import { useChanges } from "@/features/studio/raise/anatomy/useChanges"
import { useParts } from "@/features/studio/raise/anatomy/useParts"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useI18n } from "@/platform/i18n/i18n"

/** The side of a creature's page: its parts in words, or one of them (`part`) with its settings; what is to be said of its files, and Save while there is a draft. The slot stands below the parts. */
const props = defineProps({
  part: { type: String, default: "" },
  /** How often it was saved here. */
  saves: { type: Number, default: 0 },
  /** The files were changed elsewhere while there are changes here. */
  differs: { type: Boolean, default: false },
  copying: { type: Boolean, default: false },
  /** Another one for every state the keeper began to work on, "" without one. */
  beforeId: { type: String, default: "" },
  /** The keeper works on the files; what it changed is taken back later. */
  building: { type: Boolean, default: false },
  /** The timers and schedules of the trial, `{id, at}` each, the first one first. */
  wakes: { type: Array, default: () => [] },
  /** The trial is being loaded or changed. */
  waking: { type: Boolean, default: false },
  /** Writes the creature; answers whether that worked. */
  save: { type: Function, required: true },
})
defineEmits(["open", "retry", "mend", "take-files", "copy", "run-team", "discard", "wake"])

/** The answer for a config that is no YAML mapping. */
const UNREADABLE = "invalid_config"

const { t } = useI18n()
const ws = useStudioWorkspaceStore()
const store = useStudioCreatureStore()
const { parts, unsaved, told } = useParts()
const { before, changes, busy, takeBack } = useChanges(
  () => props.beforeId,
  () => props.save(),
)
const was = computed(() => (before.value ? told(before.value) : []))
const opened = computed(() => parts.value.find((one) => one.id === props.part))
</script>
