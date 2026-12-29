<template>
  <div ref="body" class="h-full min-h-0 flex flex-col" tabindex="-1" data-test="raise-chat" @focusin="focused = true" @focusout="focused = false">
    <StandingNotes v-if="instance" />
    <ConfigNotes v-if="instance" v-slot="{ said }">
      <button v-if="mendable" type="button" class="kt-tap-around shrink-0 border-none bg-transparent p-0 text-iolite dark:text-iolite-light hover:underline" data-test="raise-mend-notes" @click="$emit('mend', said)">{{ t("raise.talk.mend") }}</button>
    </ConfigNotes>
    <div v-if="instance && tab" class="flex-1 min-h-0">
      <ChatColumn :place="false" narrow />
    </div>
    <p v-else class="h-full flex items-center justify-center kt-text-caption text-warm-500">{{ t("studio.common.loading") }}</p>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"

import { useNearView } from "@/design/dom/useNearView"
import { changeDraftOf, draftKeyFor } from "@/features/chat/composer/drafts"
import { provideSpeaker } from "@/features/chat/message/talk/speaker"
import ChatColumn from "@/features/session/chat/ChatColumn.vue"
import ConfigNotes from "@/features/session/ConfigNotes.vue"
import StandingNotes from "@/features/session/StandingNotes.vue"
import { useShowsSession } from "@/features/waiting/shownBeside"
import { useRaiseSession } from "@/features/studio/raise/talk/useRaiseSession"
import { useI18n } from "@/platform/i18n/i18n"

/** The conversation of a loaded session inside Studio, with its message box. */
const props = defineProps({
  sessionId: { type: String, required: true },
  /** The creature of a team whose conversation comes forward, "" for any. */
  member: { type: String, default: "" },
  /** Another one after the session was loaded again. */
  revision: { type: String, default: "" },
  /** Who answers here, as in `features/chat/message/talk/speaker.js` without the look. */
  speaker: { type: Object, required: true },
  /** Whether the answers have the face of the creature that runs. */
  faced: { type: Boolean, default: false },
  /** `{text}` that the user goes on writing in the box. */
  words: { type: Object, default: null },
  /** Offer to have mended what its config says and KT cannot use. */
  mendable: { type: Boolean, default: false },
})
const emit = defineEmits(["mend", "told"])

const { t } = useI18n()
const focused = ref(false)
const body = ref(null)
useShowsSession(props.sessionId, useNearView(body, ref(document), { margin: 0 }))
const { instance, tab, creature, show, load } = useRaiseSession(props.sessionId, focused)
/** Of several creatures the one whose conversation is shown answers. */
const several = computed(() => instance.value?.creatures?.length > 1)
const look = computed(() => (props.faced && creature.value?.look) || "")
provideSpeaker(computed(() => ({ ...props.speaker, ...(several.value && { name: creature.value?.name || "", writeTo: creature.value ? t("raise.talk.trial.placeholder", { name: creature.value.name }) : "" }), look: look.value })))
watch([() => props.member, () => !!instance.value], ([member]) => member && show(member), { immediate: true })

/** What was put into the box last; another one takes its place unless the user went on with it. */
let put = ""
watch(
  [() => props.words, tab],
  async ([words, key]) => {
    const draft = draftKeyFor(props.sessionId, key)
    if (!words || !draft) return
    emit("told")
    changeDraftOf(draft, (now) => (now.trim() && now !== put ? `${now.trimEnd()}\n${words.text}` : words.text))
    put = words.text
    await nextTick()
    const area = body.value?.querySelector("textarea")
    area?.focus()
    area?.setSelectionRange(area.value.length, area.value.length)
  },
  { immediate: true, flush: "post" },
)
watch(
  () => props.revision,
  () => void load(),
)
</script>
