<template>
  <div v-if="chat.loaded.value && !chat.missing.value" ref="el" class="flex flex-col gap-1.5" data-test="gem-chat">
    <span :class="LABEL">{{ t("gems.chat.title") }}</span>
    <ChatBot v-for="bot in chat.bots.value" :key="bot.id" :bot="bot" :app="titleOf(bot.app)" @check="chat.check(bot.id)" @disconnect="chat.disconnect(bot.id)" @change="(place, values) => chat.changePlace(bot.id, place, values)" @forget="(place) => chat.removePlace(bot.id, place)" />
    <p v-if="!chat.apps.value.length" class="m-0 kt-text-body text-warm-600 dark:text-warm-400" data-test="gem-chat-none">
      {{ t("gems.chat.none") }} <button type="button" class="text-iolite hover:underline" @click="tabs.openTab({ kind: 'catalog', id: 'catalog', view: 'browse' })">{{ t("gems.chat.library") }}</button>
    </p>
    <button v-else-if="!connecting" type="button" class="self-start h-9 px-2.5 rounded-lg kt-text-body text-iolite hover:bg-iolite/10 flex items-center gap-1.5" data-control="chat.add" data-test="gem-chat-add" @click="connecting = true"><span class="i-carbon-add" />{{ addText }}</button>
    <ConnectBot v-else :apps="chat.apps.value" :connect="chat.connect" @done="connecting = false" />
    <p v-if="chat.error.value" class="m-0 kt-text-body text-coral-shadow dark:text-coral-light break-words" role="alert" data-test="gem-chat-error">{{ chat.error.value }}</p>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"

import { LABEL } from "@/features/gems/setup/words"
import ChatBot from "@/features/gems/tell/chat/ChatBot.vue"
import ConnectBot from "@/features/gems/tell/chat/ConnectBot.vue"
import { useChat } from "@/features/gems/tell/chat/useChat"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/** The bots a Gem is reached through from chat apps, and the way to connect one. Each change holds at once. */
const props = defineProps({
  id: { type: String, required: true },
  // Begin with connecting: the user asked for it in the setup.
  begin: { type: Boolean, default: false },
})
const { t } = useI18n()
const tabs = useTabsStore()
const chat = useChat(props.id)
const connecting = ref(props.begin)
const el = ref(null)

const titleOf = (name) => chat.apps.value.find((app) => app.name === name)?.title || name
const addText = computed(() => {
  if (chat.bots.value.length) return t("gems.chat.another")
  const only = chat.apps.value.length === 1 ? chat.apps.value[0].title : ""
  return only ? t("gems.chat.connectTo", { app: only }) : t("gems.chat.connect")
})
watch(chat.loaded, async () => {
  if (!props.begin) return
  await nextTick()
  el.value?.scrollIntoView?.({ block: "center" })
})
</script>
