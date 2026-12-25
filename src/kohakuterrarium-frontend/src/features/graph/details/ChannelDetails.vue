<template>
  <div class="flex flex-col gap-4">
    <header class="flex flex-col gap-1">
      <div class="flex items-center gap-2 min-w-0">
        <span class="text-aquamarine-shadow dark:text-aquamarine-light kt-text-title leading-none">≋</span>
        <span class="kt-text-body font-semibold font-mono text-warm-800 dark:text-warm-100 truncate">{{ channel.name }}</span>
        <span v-if="channel.closed" class="i-carbon-locked kt-text-body text-warm-500 shrink-0" :title="t('graph.team.closed')" />
      </div>
      <div class="kt-text-caption text-warm-500">{{ t("graph.channel.summary", { senders: channel.senders.length, listeners: channel.listeners.length, messages: messageCount }) }}</div>
      <div v-if="channel.description" class="kt-text-caption text-warm-600 dark:text-warm-300">{{ channel.description }}</div>
      <button v-if="owner" class="kt-text-caption text-left text-warm-500 hover:underline" data-test="channel-owner" @click="view.select('creature', owner.id)">{{ t("graph.team.madeBy", { name: owner.name }) }}</button>
    </header>

    <div class="flex flex-wrap gap-1.5">
      <button v-if="opensChat" class="kt-graph-action kt-graph-action--primary" @click="$emit('open-chat')"><span class="i-carbon-chat" />{{ t("graph.action.chat") }}</button>
      <button class="kt-graph-action" @click="actions.openChatTab(channel.sessionId, `ch:${channel.name}`)"><span class="i-carbon-launch" />{{ t("graph.action.openTab") }}</button>
    </div>

    <div v-if="last" class="rounded-lg border border-aquamarine/30 bg-aquamarine/6 p-2 kt-text-caption">
      <div class="text-warm-500 mb-0.5">{{ t("graph.channel.latest", { sender: last.sender }) }}</div>
      <div class="text-warm-700 dark:text-warm-200 break-words">{{ last.preview }}</div>
    </div>

    <form class="flex gap-1.5" @submit.prevent="post">
      <input id="graph-channel-post" v-model="draft" class="input-field flex-1 kt-text-caption" :placeholder="t('graph.channel.postPlaceholder')" />
      <button class="kt-graph-action kt-graph-action--primary" :disabled="!draft.trim() || posting" type="submit"><span class="i-carbon-send" /></button>
    </form>

    <section class="flex flex-col gap-1.5">
      <h4 class="kt-graph-section">{{ t("graph.section.members") }}</h4>
      <div v-for="m in members" :key="m.id" class="flex items-center gap-2 kt-text-caption">
        <span :class="statusStyle(shownStatus(m)).text" :title="statusText(m)">{{ statusStyle(shownStatus(m)).glyph }}</span>
        <button class="truncate text-left flex-1 hover:underline" @click="view.select('creature', m.id)">{{ m.name }}</button>
        <span class="kt-text-micro text-aquamarine-shadow dark:text-aquamarine-light">{{ m.way }}</span>
      </div>
      <div v-if="!members.length" class="kt-text-caption text-warm-400">{{ t("graph.channel.noMembers") }}</div>
      <label class="flex items-start gap-2 kt-text-caption text-warm-600 dark:text-warm-300 cursor-pointer">
        <input :key="nonce" type="checkbox" class="mt-0.5 accent-iolite" :checked="channel.closed" data-test="channel-closed" @change="setClosed($event.target.checked)" />
        <span>{{ t("graph.team.closed") }}</span>
      </label>
      <AttentionRule :rule="ruleOf(channel)" :above="all" :change="(attention) => actions.updateChannel(channel, { attention })" />
    </section>

    <section class="pt-2 border-t border-warm-200 dark:border-warm-700">
      <button class="kt-graph-action kt-graph-action--danger" @click="$emit('confirm', channelDeleteRequest(view, actions, t, channel))"><span class="i-carbon-trash-can" />{{ t("graph.action.removeChannel") }}</button>
    </section>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { shownStatus, statusStyle } from "@/features/session/model/creatureStatus"
import { channelDeleteRequest } from "@/features/graph/details/deleteRequests"
import AttentionRule from "@/features/room/attention/AttentionRule.vue"
import { ruleOf, useAttentionOfAll } from "@/features/room/attention/attention"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { useStatusText } from "@/features/graph/useStatusText"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  view: { type: Object, required: true },
  actions: { type: Object, required: true },
  // Whether its conversation can open beside these details.
  opensChat: { type: Boolean, default: true },
  channel: { type: Object, required: true },
})
defineEmits(["open-chat", "confirm"])

const { t } = useI18n()
const statusText = useStatusText()
const live = useGraphLiveStore()
const all = useAttentionOfAll()
const draft = ref("")
const posting = ref(false)
const nonce = ref(0)

const last = computed(() => live.lastMessages[props.channel.id] || null)
const messageCount = computed(() => props.channel.messageCount)
const owner = computed(() => props.view.model.creatures.find((c) => c.id === props.channel.creatorId) || null)

const members = computed(() => {
  const ids = new Set([...props.channel.senders, ...props.channel.listeners])
  return props.view.model.creatures
    .filter((c) => ids.has(c.id))
    .map((c) => {
      const send = props.channel.senders.includes(c.id)
      const listen = props.channel.listeners.includes(c.id)
      return { ...c, way: t(send && listen ? "graph.edge.mode.both" : send ? "touch.graph.sends" : "touch.graph.listens") }
    })
})

async function setClosed(closed) {
  await props.actions.updateChannel(props.channel, { closed })
  // Shows the server's value again when the change was refused.
  nonce.value += 1
}

async function post() {
  const content = draft.value.trim()
  if (!content) return
  posting.value = true
  const ok = await props.actions.postToChannel(props.channel, content)
  posting.value = false
  if (ok) draft.value = ""
}
</script>
