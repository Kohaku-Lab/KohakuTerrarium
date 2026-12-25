<template>
  <div ref="body" class="h-full min-h-0 flex flex-col" tabindex="-1" data-test="raise-chat" @focusin="focused = true" @focusout="focused = false">
    <StandingNotes v-if="instance" />
    <ConfigNotes v-if="instance" v-slot="{ said }">
      <button v-if="mendable" type="button" class="kt-tap-around shrink-0 border-none bg-transparent p-0 text-iolite dark:text-iolite-light hover:underline" data-test="raise-mend-notes" @click="$emit('mend', said)">{{ t("raise.talk.mend") }}</button>
    </ConfigNotes>
    <div v-if="instance && tab" class="flex-1 min-h-0">
      <ChatColumn :strip="false" :place="false" narrow />
    </div>
    <p v-else class="h-full flex items-center justify-center kt-text-caption text-warm-500">{{ t("studio.common.loading") }}</p>
  </div>
</template>

<script setup>
import { ref, watch } from "vue"

import { useNearView } from "@/design/dom/useNearView"
import ChatColumn from "@/features/chat/column/ChatColumn.vue"
import ConfigNotes from "@/features/session/ConfigNotes.vue"
import StandingNotes from "@/features/session/StandingNotes.vue"
import { useShowsSession } from "@/features/shell/waiting/shownBeside"
import { useRaiseSession } from "@/features/studio/raise/talk/useRaiseSession"
import { useI18n } from "@/platform/i18n/i18n"

/** The conversation of a loaded session inside Studio, with its message box. */
const props = defineProps({
  sessionId: { type: String, required: true },
  /** Another one after the session was loaded again. */
  revision: { type: String, default: "" },
  /** Offer to have mended what its config says and KT cannot use. */
  mendable: { type: Boolean, default: false },
})
defineEmits(["mend"])

const { t } = useI18n()
const focused = ref(false)
const body = ref(null)
useShowsSession(props.sessionId, useNearView(body, ref(document), { margin: 0 }))
const { instance, tab, load } = useRaiseSession(props.sessionId, focused)
watch(
  () => props.revision,
  () => void load(),
)
</script>
