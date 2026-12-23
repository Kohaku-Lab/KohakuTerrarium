<template>
  <span class="flex items-center gap-1.5 min-w-0" :title="text" data-test="guest-presence"
    ><GuestMark /><span class="truncate">{{ text }}</span></span
  >
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import GuestMark from "@/design/GuestMark.vue"
import { guestsAPI } from "@/features/guests/guestsApi"
import { presenceText } from "@/features/symbionts/model/presence"
import { useI18n } from "@/platform/i18n/i18n"
import { createVisibilityInterval } from "@/platform/time/visibilityInterval"

/** Whether the outside agent `guestId` of the session hears a message now, read again while shown. */
const props = defineProps({ sessionId: { type: String, required: true }, guestId: { type: String, required: true } })

const LOOK_MS = 5000
const { t } = useI18n()
const row = ref(null)

const text = computed(() => {
  const mark = t("guests.mark")
  if (!row.value) return mark
  const parts = [mark, presenceText(row.value, t)]
  if (!row.value.waiting) parts.push(t("guests.readsLater"))
  return parts.join(" · ")
})

async function look() {
  const id = props.guestId
  const { guests } = await guestsAPI.list(props.sessionId).catch(() => ({ guests: null }))
  if (guests && id === props.guestId) row.value = guests.find((guest) => guest.guest_id === id) || null
}

const timer = createVisibilityInterval(look, LOOK_MS, { immediate: true })
onMounted(timer.start)
onBeforeUnmount(() => timer.stop())
watch(
  () => props.guestId,
  () => {
    row.value = null
    look()
  },
)
</script>
