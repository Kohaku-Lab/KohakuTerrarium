<template>
  <img v-if="shown && !failed" :src="shown" alt="" draggable="false" class="w-9 h-9 -my-0.5 -ml-1 shrink-0 rounded-md object-cover" data-test="attachment-picture" @error="failed = true" />
  <span v-else class="shrink-0" :class="attachmentIcon(attachment)" />
</template>

<script setup>
import { computed, onScopeDispose, ref, watch } from "vue"

import { attachmentIcon } from "@/features/chat/composer/composerAttachments"

/** What stands before the name of an attachment in a draft: the picture itself, or an icon of its kind. */
const props = defineProps({ attachment: { type: Object, required: true } })

const own = ref("")
const failed = ref(false)
const isPicture = computed(() => props.attachment.kind === "image")
const shown = computed(() => own.value || (isPicture.value && props.attachment.existingPart?.image_url?.url) || "")

function letGo() {
  if (own.value) URL.revokeObjectURL(own.value)
  own.value = ""
}
watch(
  () => isPicture.value && props.attachment.file,
  (file) => {
    letGo()
    failed.value = false
    if (file) own.value = URL.createObjectURL(file)
  },
  { immediate: true },
)
onScopeDispose(letGo)
</script>
