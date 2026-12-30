<template>
  <div class="max-w-xl flex flex-col gap-7" data-test="gem-settings">
    <WhoPart v-model:draft="draft" />
    <WishPart v-model:draft="draft" />
    <MemoryPart v-model:draft="draft" :memory="choices.memory" :gem="gem.id" />
    <ScreensPart v-model:draft="draft" />
    <ModelPart v-model:draft="draft" :models="choices.models" :standard="choices.standard" :known="known.standard" />
    <BasePart v-model:draft="draft" :creatures="choices.creatures" :held="held" />
    <FoldersPart v-model:draft="draft" :projects="choices.projects" :known="known.projects" />
    <p class="m-0 -mt-4" :class="HINT" data-test="gem-reach">{{ known.options ? t(reachText(choices.everywhere)) : "&nbsp;" }}</p>
    <LoadingLine v-if="!known.options" />
    <template v-else>
      <IdeasPart v-model:draft="draft" :git="choices.git" />
      <RhythmPart v-model:draft="draft" :slots="choices.slots" :gem="gem.id" />
      <TimesPart v-model:draft="draft" :slots="choices.slots" :offset="gem.utc_offset ?? null" />
      <HappensPart v-model:draft="draft" />
    </template>
    <TellPart v-model:draft="draft"><ChatApps :id="gem.id" :begin="beginChat && known.options" @begun="$emit('chat-begun')" /></TellPart>
    <QuietPart v-model:draft="draft" />
    <div class="kt-v2-line border-t pt-5 flex items-center gap-3">
      <p class="m-0 flex-1 kt-text-caption text-warm-600 dark:text-warm-400">{{ t("gems.settings.removeHint") }}</p>
      <button type="button" class="h-9 px-3 rounded-lg kt-text-body text-coral-shadow dark:text-coral-light hover:bg-coral/10" data-test="gem-remove" @click="$emit('remove')">{{ t("gems.settings.remove", { name: gem.name }) }}</button>
    </div>
    <footer v-if="changed" class="kt-v2-canvas kt-v2-line sticky -bottom-5 -mb-5 z-1 py-3 flex flex-wrap items-center gap-2 border-t" data-test="gem-changed">
      <button type="button" class="h-9 px-4 rounded-lg kt-text-body font-medium bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50" :disabled="!canSend(draft)" data-test="gem-save" @click="$emit('save', draft)">{{ t("common.save") }}</button>
      <button type="button" class="h-9 px-3 rounded-lg kt-text-body text-warm-700 dark:text-warm-200 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" data-test="gem-discard" @click="draft = draftOf(gem)">{{ t("studio.frame.discard") }}</button>
      <span class="kt-text-caption text-warm-600 dark:text-warm-400">{{ t("gems.settings.saveHint") }}</span>
    </footer>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { canSend, changesOf, draftOf, sameDraft, withChanges } from "@/features/gems/model/draft"
import LoadingLine from "@/design/LoadingLine.vue"
import MemoryPart from "@/features/gems/setup/MemoryPart.vue"
import ModelPart from "@/features/gems/setup/ModelPart.vue"
import RhythmPart from "@/features/gems/setup/RhythmPart.vue"
import ScreensPart from "@/features/gems/setup/ScreensPart.vue"
import WhoPart from "@/features/gems/setup/WhoPart.vue"
import WishPart from "@/features/gems/setup/WishPart.vue"
import BasePart from "@/features/gems/setup/more/BasePart.vue"
import FoldersPart from "@/features/gems/setup/more/FoldersPart.vue"
import HappensPart from "@/features/gems/setup/more/HappensPart.vue"
import IdeasPart from "@/features/gems/setup/more/IdeasPart.vue"
import QuietPart from "@/features/gems/setup/more/QuietPart.vue"
import TimesPart from "@/features/gems/setup/more/TimesPart.vue"
import TellPart from "@/features/gems/tell/TellPart.vue"
import ChatApps from "@/features/gems/tell/chat/ChatApps.vue"
import { useChoices } from "@/features/gems/setup/useChoices"
import { reachText } from "@/features/gems/setup/reach"
import { HINT } from "@/design/settings/formText"
import { useUnsaved } from "@/features/gems/store/useUnsaved"
import { useI18n } from "@/platform/i18n/i18n"

/** Everything that can be set for a Gem that lives, on one page; what is changed holds from its next wake on, and waits here until it is saved or discarded. */
const props = defineProps({
  gem: { type: Object, required: true },
  // Begin at connecting a chat app.
  beginChat: { type: Boolean, default: false },
})
defineEmits(["save", "remove", "chat-begun"])

const { t } = useI18n()
const { choices, known } = useChoices()
const unsaved = useUnsaved(props.gem.id, () => props.gem)
const draft = ref(unsaved.draft())
const changed = computed(() => !sameDraft(draft.value, draftOf(props.gem)))
// It is known only for what is saved.
const held = computed(() => {
  const { model, settings } = draft.value
  const isSaved = model === props.gem.model && settings.compact_at === props.gem.settings.compact_at
  return (isSaved && props.gem.length) || 0
})

watch(draft, (now) => unsaved.keep(now), { deep: true })
// Saved, or changed somewhere else: what was not touched here follows.
watch(
  () => JSON.stringify(draftOf(props.gem)),
  (now, before) => (draft.value = withChanges(JSON.parse(now), changesOf(draft.value, JSON.parse(before)))),
)
// A save that went through takes its changes away, also where the server wrote them another way.
watch(unsaved.isUnsaved, (waits) => !waits && (draft.value = draftOf(props.gem)))
</script>
