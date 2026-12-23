<template>
  <ChatColumn narrow />
</template>

<script setup>
import { toRef } from "vue"

import { useChatStore } from "@/features/chat/store/chat"
import ChatColumn from "@/features/session/chat/ChatColumn.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/**
 * The room of a channel beside the graph. Pages and dialogs it opens belong to
 * the session, so they are reached through the session's own tab.
 */
const props = defineProps({
  instance: { type: Object, required: true },
  refresh: { type: Function, required: true },
})

const chat = useChatStore()
const tabs = useTabsStore()
const instance = toRef(props, "instance")
const ctx = createSessionV2({ instance, instanceId: toRef(() => props.instance.id), chat, refresh: () => props.refresh() })
const openSession = () => tabs.openSurface(ctx.sessionId.value, "chat", { initialTab: chat.activeTab })
for (const way of ["setTab", "openSettings", "openWidget", "openSide", "openSheet", "openAdd"]) ctx[way] = openSession
provideSessionV2(ctx)
</script>
