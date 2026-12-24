<template>
  <section v-text-place="hasText && 'canvas'" class="kt-v2 h-full min-h-0 flex flex-col" data-test="saved-pearl">
    <header class="kt-v2-line shrink-0 flex items-center gap-1 min-h-11 px-2 border-b">
      <button v-if="!isCompact" type="button" class="shrink-0 w-9 h-9 grid place-items-center rounded-lg text-warm-500 hover:bg-warm-500/10" :title="t('common.back')" :aria-label="t('common.back')" data-test="saved-pearl-back" @click="$emit('back')"><span class="i-carbon-arrow-left" /></button>
      <span v-if="shown" class="min-w-0 flex-1 text-left" :class="isCompact ? 'pl-2' : ''">
        <b class="block truncate kt-text-body leading-[18px] font-medium text-warm-800 dark:text-warm-100" :title="shown.title">{{ shown.title || t("pearl.name") }}</b>
        <small class="block truncate kt-text-caption leading-4 text-warm-500">{{ [t(`pearl.kind.${shown.kind}`), t("pearl.version", { n: shown.number }), t("pearl.savedCopy")].join(" · ") }}</small>
      </span>
      <span v-else class="flex-1" />
      <TextSizeButton v-if="hasText" place="canvas" class="w-9 h-9 rounded-lg text-warm-500 hover:bg-warm-500/10" />
      <button type="button" class="shrink-0 h-9 px-2 rounded-lg kt-text-body text-iolite dark:text-iolite-light hover:bg-warm-500/10" data-test="saved-pearl-conversation" @click="$emit('conversation')">{{ t("machine.readConversation") }}</button>
    </header>
    <p v-if="error" class="m-auto px-6 text-center kt-text-body text-coral" role="alert">{{ error }}</p>
    <p v-else-if="!shown" class="m-auto kt-text-body text-warm-500">{{ t("pearl.loading") }}</p>
    <div v-else class="flex-1 min-h-0">
      <AppFrame v-if="shown.kind === 'page'" class="h-full" :widget="{ id: shown.pearl_id, title: shown.title, surface: 'canvas', spec: { data: shown.data, allowed_hosts: shown.allowed_hosts }, state: shown.state || {}, awaiting: false }" :html="shown.html" :allowed-hosts="shown.allowed_hosts" bridge :bar="false" fill />
      <div v-else-if="shown.kind === 'image'" class="h-full overflow-auto p-4 flex bg-warm-100 dark:bg-warm-950"><img :src="savedPicture({ session: pearl.session, artifact: shown.artifact })" :alt="shown.title" class="m-auto max-w-full max-h-full rounded object-contain" data-test="saved-pearl-image" /></div>
      <CodeFileView v-else-if="shown.kind === 'code'" :style="textZoom('canvas')" :text="shown.text" :language="pearlLanguage(shown)" />
      <div v-else class="h-full overflow-auto" :style="textZoom('canvas')" data-test="saved-pearl-doc">
        <div class="md-document max-w-3xl mx-auto px-5 py-4 kt-text-emphasis text-warm-800 dark:text-warm-200"><MarkdownRenderer :content="shown.text" :can-pin="false" /></div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, shallowRef } from "vue"

import { MarkdownRenderer } from "@kohakuterrarium/chat-ui"
import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import { pearlLanguage } from "@/features/canvas/cards/pearlText"
import { pearlsAPI, savedPicture } from "@/features/canvas/store/pearlsApi"
import AppFrame from "@/features/chat/widgets/app/AppFrame.vue"
import CodeFileView from "@/features/session/side/file/CodeFileView.vue"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { textZoom } from "@/platform/textSize/sizes"
import { vTextPlace } from "@/platform/textSize/textPlace"

/**
 * The newest version of a pearl as the server's copy of its session has it, to look at
 * while the machine of that session is away. `pearl` is `{session, creature, pearl_id}`.
 */
const props = defineProps({ pearl: { type: Object, required: true } })
defineEmits(["back", "conversation"])

const { t } = useI18n()
// On a phone the page around this one leads back.
const { isCompact } = useDensity()
const shown = shallowRef(null)
const hasText = computed(() => ["doc", "code"].includes(shown.value?.kind))
const error = shallowRef("")

onMounted(async () => {
  try {
    shown.value = await pearlsAPI.saved(props.pearl)
  } catch (err) {
    error.value = t("pearl.loadFailed", { error: err?.response?.data?.detail || err?.message || String(err) })
  }
})
</script>
