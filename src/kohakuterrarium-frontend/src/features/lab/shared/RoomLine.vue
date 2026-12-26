<template>
  <span :title="`#${room.name} ${who}: ${text}`" data-test="lab-room"
    ><span class="text-aquamarine-shadow dark:text-aquamarine-light">#</span>{{ room.name }} · <b class="font-medium">{{ who }}</b
    >: {{ text }}</span
  >
</template>

<script setup>
import { computed, shallowRef, watchEffect } from "vue"

import { loadPart } from "@/platform/pageVersion/lazyView"
import { plainLine } from "@/state/message/plainText"
import { useI18n } from "@/platform/i18n/i18n"

/** What was said last in the rooms of a team; `room` is one of the rooms store. */
const props = defineProps({ room: { type: Object, required: true } })

// Inline UI and the names of pictures and files take the code of a chat to put into words.
const MORE_THAN_WORDS = /<[a-z]|\[(?:inline UI|image|file|attachment)\b/
const UI = /<ui(?=[\s>/])[\s\S]*?(?:<\/ui>|$)/g

const { t } = useI18n()
const inWords = shallowRef(null)
const last = computed(() => props.room.last)
const who = computed(() => (last.value.sender === "human" && !last.value.sender_id ? t("chat.you") : last.value.sender))
const isMore = computed(() => MORE_THAN_WORDS.test(last.value.text || ""))
const text = computed(() => (isMore.value && inWords.value ? inWords.value(last.value.text) : plainLine((last.value.text || "").replace(UI, "[inline UI]"))))
watchEffect(async () => {
  if (!isMore.value || inWords.value) return
  const { useLine } = await loadPart(() => import("@/features/lab/shared/roomWords")).catch(() => ({}))
  if (useLine) inWords.value = useLine()
})
</script>
