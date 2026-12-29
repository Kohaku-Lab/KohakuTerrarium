<template>
  <button v-if="team.length" type="button" :class="ROW" data-test="gem-given-team" @click="openSession">
    <span class="i-carbon-user-multiple shrink-0" /><span class="min-w-0 break-words">{{ text(team.length, teamWorks) }}</span
    ><span class="i-carbon-chevron-right shrink-0" />
  </button>
  <button v-for="row in begun" :key="row.runtime_id" type="button" :class="ROW" :data-test="`gem-given-${row.runtime_id}`" @click="conversations.openSurface(row, 'chat')">
    <span class="i-carbon-chat shrink-0" /><span class="min-w-0 truncate">{{ t("gems.stream.givenSession", { name: nameOf(row.runtime_id) }) }}</span
    ><span class="i-carbon-chevron-right shrink-0" />
  </button>
</template>

<script setup>
import { computed } from "vue"

import { useSessionV2 } from "@/features/session/model/sessionContext"
import { conversationOptions, isCreatureBusy } from "@/state/sessions/members/creatures"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useSessionNames } from "@/state/sessions/names/useSessionNames"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/** The work a Gems gave away, below the newest message: the creatures of its own session, and each session it began that is at work. */
const props = defineProps({ name: { type: String, required: true } })

const ROW = "self-start max-w-full px-3 py-1.5 rounded-lg kt-v2-card kt-v2-b border flex items-center gap-2 text-left kt-text-caption text-warm-600 dark:text-warm-300 hover:text-warm-800 dark:hover:text-warm-100"

const { t } = useI18n()
const ctx = useSessionV2()
const tabs = useTabsStore()
const conversations = useConversationsStore()
const { nameOf } = useSessionNames()
const team = computed(() => conversationOptions(ctx.instance.value, ctx.chat._rootSourceName).filter((one) => one.kind === "creature" && one.key !== ctx.sole.value))
const teamWorks = computed(() => team.value.filter((one) => isCreatureBusy(ctx.chat, one.key)).length)
const begun = computed(() => conversations.liveRows.filter((row) => row.started_by === props.name && row.turn?.state === "running"))
const text = (n, working) => t(`gems.stream.given${n === 1 ? "One" : ""}${working ? "Works" : ""}`, { n, working })

const openSession = () => tabs.openSurface(ctx.instanceId.value, "chat", { whole: true })
</script>
