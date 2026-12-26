<template>
  <span v-if="files.length" class="flex items-center gap-1.5 min-w-0 max-w-1/2 px-2 py-0.5 rounded-md bg-iolite/8 border border-iolite/20 kt-text-caption" :title="files.map((file) => file.name).join('\n')" data-test="queue-files">
    <span class="shrink-0" :class="attachmentIcon(files[0])" />
    <span class="truncate max-w-52">{{ files[0].name }}</span>
    <span v-if="files.length > 1" class="shrink-0">+{{ files.length - 1 }}</span>
  </span>
</template>

<script setup>
import { computed } from "vue"

import { contentToEditableDraft } from "@/features/chat/composer/chatAttachments"
import { splitAnswered } from "@/state/message/answered"
import { attachmentIcon } from "@/features/chat/composer/composerAttachments"

/** What a queued message carries beside its words: the first by name, the number of the others. */
const props = defineProps({ message: { type: Object, required: true } })

// One that this page did not send is known by the names of its files only.
const named = (name) => ({ name, kind: "file" })
const files = computed(() => props.message.files?.map(named) || contentToEditableDraft(splitAnswered(props.message.rawContent ?? "").rest).attachments)
</script>
