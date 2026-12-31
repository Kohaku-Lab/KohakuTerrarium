<template>
  <div v-if="creature.error" class="px-6 py-16 flex flex-col items-center gap-3 text-center" data-test="design-unreadable">
    <span class="i-carbon-warning kt-text-h2 text-coral" aria-hidden="true" />
    <p class="max-w-xl kt-text-body text-coral whitespace-pre-line [overflow-wrap:anywhere]">{{ creature.error.message || t("studio.common.error") }}</p>
    <div class="flex flex-wrap justify-center gap-2">
      <KButton v-if="creature.error.code === UNREADABLE" variant="primary" data-test="parts-mend" :disabled="building" @click="raised.askKeeper(t('raise.talk.mendText', { fault: creature.error.message }))">{{ t("raise.talk.mend") }}</KButton>
      <KButton variant="ghost" @click="raised.reload()">{{ t("common.retry") }}</KButton>
    </div>
  </div>
  <LoadingLine v-else-if="!creature.saved" class="p-6" />
  <div v-else class="empty:hidden" :class="{ 'st-stays': refused }" data-test="design-notes">
    <NeedsBand :needs="raised.state.value?.needs" :give="raised.give" />
    <div v-if="raised.differs.value" class="kt-v2-line border-b px-7 tight:px-4 py-2 flex flex-wrap items-center gap-x-4 gap-y-1 kt-text-caption" role="status" data-test="files-differ">
      <span class="flex-1 min-w-48">{{ t("raise.differs") }}</span>
      <button type="button" class="st-link kt-tap-around" data-test="files-take" @click="raised.takeFiles">{{ t("raise.takeFiles") }}</button>
      <button type="button" class="st-link kt-tap-around" data-test="files-mine" @click="raised.keepMine">{{ t("design.keepMine") }}</button>
    </div>
    <div v-if="refused" class="kt-v2-line border-b px-7 tight:px-4 py-2 flex flex-col gap-2" data-test="design-refused">
      <RefusalLine v-if="creature.refusal" class="!border-0 rounded-lg" :refusal="creature.refusal" unsaved />
      <ValidationBanner v-if="creature.validationErrors.length" :errors="creature.validationErrors" />
      <button type="button" class="self-start st-link kt-text-caption" data-test="design-undo" @click="creature.discard()">{{ t("design.undo") }}</button>
    </div>
    <RunningNote v-if="raised.saves.value" :creatures="[creature.name]" :saves="raised.saves.value" :except="tried" />
    <PackageNote v-if="ws.summary?.package" :pkg="ws.summary.package" class="kt-v2-line border-b px-7 tight:px-4 py-2">
      <KButton size="sm" variant="secondary" icon="i-carbon-copy" :disabled="copying || creature.saving" data-test="creature-copy" @click="$emit('copy')">{{ t(copyTexts(ws.summary.package).button) }}</KButton>
    </PackageNote>
  </div>
</template>

<script setup>
import { computed } from "vue"

import LoadingLine from "@/design/LoadingLine.vue"
import PackageNote from "@/features/catalog/PackageNote.vue"
import { copyTexts } from "@/features/catalog/packageCopy"
import KButton from "@/features/studio/common/KButton.vue"
import RefusalLine from "@/features/studio/common/RefusalLine.vue"
import RunningNote from "@/features/studio/common/RunningNote.vue"
import ValidationBanner from "@/features/studio/common/ValidationBanner.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import NeedsBand from "@/features/studio/raise/needs/NeedsBand.vue"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { useI18n } from "@/platform/i18n/i18n"

/** Above the design: what stops the creature, and what is to be said of its files. */
defineProps({ copying: { type: Boolean, default: false } })
defineEmits(["copy"])

/** The answer for a config that is no YAML mapping. */
const UNREADABLE = "invalid_config"

const { t } = useI18n()
const ws = useStudioWorkspaceStore()
const { creature, raised } = useDesign()
/** The trial takes the files at its next message, and a comparison is of older ones. */
const tried = computed(() => {
  const { trial, compared } = raised.state.value || {}
  return [trial, ...(compared?.sides || [])].map((one) => one?.session_id).filter(Boolean)
})
/** What the files did not take is in sight wherever the page is scrolled to. */
const refused = computed(() => !!creature.refusal || creature.validationErrors.length > 0)
const building = computed(() => !!raised.state.value?.keeper?.busy)
</script>
