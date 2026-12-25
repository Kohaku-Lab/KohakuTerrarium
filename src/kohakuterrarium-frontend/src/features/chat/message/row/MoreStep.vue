<template>
  <div v-if="offered" class="flex justify-end px-3 pb-2">
    <KButton size="sm" variant="primary" data-action="allow-more" :disabled="asking" @click="goOn">{{ t("chat.stopped.goOn", { more: message.stopParts.more }) }}</KButton>
  </div>
</template>

<script setup>
import { computed, inject, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { AFTER_LIMIT } from "@/features/chat/message/refused/messageError.js"

/** Has the creature go on beyond the limit that ended the turn of `message`, while that is its last one. */
const props = defineProps({
  message: { type: Object, required: true },
})

const { t } = useI18n()
const way = inject(AFTER_LIMIT, null)
const asking = ref(false)
const offered = computed(() => way?.last.value === props.message.id)

async function goOn() {
  asking.value = true
  await way.goOn()
  asking.value = false
}
</script>
