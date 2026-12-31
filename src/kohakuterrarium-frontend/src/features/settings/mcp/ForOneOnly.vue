<template>
  <p class="m-0 -mt-3 kt-text-body text-warm-500 leading-relaxed [text-wrap:pretty]" data-test="mcp-for-one">
    {{ before }}<button v-if="target" type="button" class="text-iolite hover:underline text-left" data-test="mcp-to-conversation" @click="open">{{ t("settings.mcp.forOne.place") }}</button><template v-else>{{ t("settings.mcp.forOne.place") }}</template
    >{{ after }}
  </p>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"

/** Where a server is given to one creature, one conversation or one project: in the conversation that was open last. */
const { t } = useI18n()
const conversations = useConversationsStore()
const tabs = useTabsStore()

const GAP = "\u0000"
const parts = computed(() => t("settings.mcp.forOne", { place: GAP }).split(GAP))
const before = computed(() => parts.value[0])
const after = computed(() => parts.value[1] || "")

/** The running conversation that a tab shows, else the first one that runs; "" without any. */
const target = computed(() => {
  const running = conversations.ownLiveRows.map((row) => row.runtime_id).filter(Boolean)
  const shown = tabs.tabs.filter((tab) => tab.kind === "attach" && running.includes(tab.target))
  return (shown.at(-1)?.target || running[0]) ?? ""
})

const open = () => tabs.openSurface(target.value, "chat", { whole: true, then: { way: "openSettings", args: ["modules", { kind: "servers" }] } })
</script>
