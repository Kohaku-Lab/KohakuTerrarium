<template>
  <div class="flex flex-col gap-1.5" data-test="symbiont-composer">
    <VoiceLine :voice="voice" />
    <ChatComposer ref="composerEl" v-model="text" v-model:attachments="attachments" managed-submit :compact-mode="isCompact" :host-attach="isCompact" :show-context-actions="false" :placeholder="placeholder" :labels="labels" :attachment-transform="namePastedFile" :pasted-files-text="pastedPaths" :paste-context="id" @attach="attaching = true" @submit="send" @error="(error) => ElMessage.error(attachmentErrorText(error, t))">
      <template #toolbar><VoiceButton :voice="voice" class="h-7 min-w-7 [@media(pointer:coarse)]:h-11 [@media(pointer:coarse)]:min-w-11 flex items-center justify-center rounded-md text-warm-500" /><span class="flex-1" /></template>
      <template #attachment-icon="{ attachment }"><AttachmentMark :attachment="attachment" /></template>
      <template #attachments-note><GivenNotes :attachments="attachments" by-place /></template>
      <template #remove-icon><span class="i-carbon-close" /></template>
      <template #file-icon><span class="i-carbon-add" /></template>
      <template #image-icon><span class="i-carbon-image" /></template>
      <template #more-icon><span class="i-carbon-add" /></template>
      <template #send-icon><span :class="sending ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-send points-right'" /></template>
    </ChatComposer>
    <AttachSheet v-if="attaching" @close="attaching = false" @back="attaching = false" @files="attachFiles" />
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed, ref } from "vue"

import AttachmentMark from "@/features/chat/composer/AttachmentMark.vue"
import AttachSheet from "@/features/chat/composer/AttachSheet.vue"
import ChatComposer from "@/features/chat/composer/ChatComposer.vue"
import GivenNotes from "@/features/chat/composer/GivenNotes.vue"
import { attachmentErrorText, buildMessageParts, namePastedFile } from "@/features/chat/composer/chatAttachments"
import { symbiontsAPI } from "@/features/symbionts/api"
import { useVoiceBox } from "@/features/voice/hearing/useVoiceBox"
import VoiceButton from "@/features/voice/hearing/VoiceButton.vue"
import VoiceLine from "@/features/voice/hearing/VoiceLine.vue"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { pastedPaths } from "@/platform/desktop/useDesktopFileDrop"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { useV2T } from "@/platform/i18n/sessionTexts"

/** The message box of an agent that manages KT: words, pictures and files. `say(text, files)` sends them and gives whether that went well; what was not sent stays in the box. */
const props = defineProps({
  id: { type: String, required: true },
  placeholder: { type: String, required: true },
  say: { type: Function, required: true },
})

const { t } = useI18n()
const vt = useV2T()
const { isCompact } = useDensity()
const composerEl = ref(null)
const text = ref("")
const attachments = ref([])
const attaching = ref(false)
const sending = ref(false)
const voice = useVoiceBox({ text, box: () => composerEl.value?.textarea, place: `symbiont:${props.id}` })

const labels = computed(() => ({
  attach: t("touch.attach.title"),
  attachFile: t("chat.attachFile"),
  attachImage: t("chat.attachImage"),
  message: props.placeholder,
  moreActions: t("chat.moreActions"),
  removeAttachment: vt("composer.remove"),
  send: t("chat.sendMessage"),
}))

function attachFiles(files, kind) {
  attaching.value = false
  composerEl.value?.addFiles(files, kind)
}

// Where a file too large for a message went, so that sending again brings it once.
const brought = new WeakMap()
async function saveFile(file) {
  try {
    if (!brought.has(file)) brought.set(file, await symbiontsAPI.bring(props.id, file))
    return brought.get(file)
  } catch (error) {
    if (error.response) throw error
    throw Object.assign(new Error("not saved"), { code: "not-saved", name: file.name })
  }
}

async function send() {
  if (sending.value) return
  sending.value = true
  const typed = text.value
  const files = [...attachments.value]
  try {
    const parts = await buildMessageParts("", files, { saveFile })
    if (await props.say(typed.trim(), parts)) {
      // What was added meanwhile is for the next message.
      if (text.value.startsWith(typed)) text.value = text.value.slice(typed.length).trimStart()
      attachments.value = attachments.value.filter((one) => !files.includes(one))
    }
  } catch (error) {
    ElMessage.error(error.response ? apiErrorDetail(error) : attachmentErrorText(error, t))
  }
  sending.value = false
}
</script>

<style scoped src="@/features/chat/composer/composer-look.css"></style>
