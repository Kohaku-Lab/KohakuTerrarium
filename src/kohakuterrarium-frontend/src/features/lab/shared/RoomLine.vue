<template>
  <span :title="`#${room.name} ${who}: ${text}`" data-test="lab-room"
    ><span class="text-aquamarine-shadow dark:text-aquamarine-light">#</span>{{ room.name }} · <b class="font-medium">{{ who }}</b
    >: {{ text }}</span
  >
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** What was said last in the rooms of a team; `room` is one of the rooms store. */
const props = defineProps({ room: { type: Object, required: true } })

const { t } = useI18n()
const last = computed(() => props.room.last)
const who = computed(() => (last.value.sender === "human" && !last.value.sender_id ? t("chat.you") : last.value.sender))
const text = computed(() => last.value.text.replace(/[*`]/g, ""))
</script>
