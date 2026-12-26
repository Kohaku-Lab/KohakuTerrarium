<template>
  <header ref="barEl" class="kt-tap kt-v2-chrome kt-v2-tabbar shrink-0 h-11 flex items-end gap-3 px-3 tight:gap-1.5 tight:px-2">
    <div class="h-9 [@media(pointer:coarse)]:h-11 flex items-center gap-2 min-w-3.5 max-w-56 tight:shrink-[99999]">
      <span class="w-3.5 shrink-0 flex justify-center kt-text-body"><CreatureMark :state="state" /></span>
      <!-- The configuration goes out of sight as a whole when the name needs the room, and the name when it would be a letter or two. -->
      <div class="min-w-0 h-5 overflow-hidden flex flex-wrap items-center gap-x-2">
        <span class="hidden tight:block w-px h-5 -mr-2.25" />
        <InlineName ref="nameEl" role="heading" aria-level="1" class="max-w-full tight:min-w-12 leading-5 kt-text-body font-semibold text-warm-800 dark:text-warm-100 truncate" :title="name" :value="name" :disabled="!sessionTitle.canRename.value" :rename="sessionTitle.rename" />
        <span v-if="config" class="max-w-full truncate leading-5 kt-text-caption text-warm-500" :title="config" data-test="session-config">{{ config }}</span>
      </div>
      <component :is="studioLink" :creature="sole" icon class="kt-tap-around h-5 kt-text-body tight:hidden" />
    </div>
    <TabSwitcher ref="tabsEl" :labels="roomy" />
    <div class="h-9 [@media(pointer:coarse)]:h-11 flex-1 flex items-center gap-3 overflow-hidden kt-text-caption text-warm-500" :class="told ? 'min-w-24' : 'min-w-0'" data-test="session-bar-items"><WaitingLine v-if="told" :asks="[...asks, ...left]" class="max-w-80" @pick="answer" /><StatusItems side="left" /><span class="flex-1" /><StatusItems side="right" /></div>
    <TextSizeButton v-if="ctx.tab.value === 'chat'" place="chat" class="shrink-0 mb-1 [@media(pointer:coarse)]:mb-0 w-7 h-7 rounded-md text-warm-500 hover:text-warm-800 dark:hover:text-warm-200 hover:bg-warm-500/10" />
    <button v-if="!away" class="shrink-0 mb-1 [@media(pointer:coarse)]:mb-0 w-7 h-7 flex items-center justify-center rounded-md text-warm-500 hover:text-coral hover:bg-coral/10" :title="t('stop')" data-test="v2-stop" @click="$emit('stop')"><span class="i-carbon-stop-filled-alt" /></button>
  </header>
</template>

<script setup>
import { computed, ref } from "vue"

import CreatureMark from "@/design/marks/CreatureMark.vue"
import InlineName from "@/design/InlineName.vue"
import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import TabSwitcher from "@/features/session/bar/TabSwitcher.vue"
import { useTabRoom } from "@/features/session/bar/useTabRoom"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { allStopped, besideSoleName, creatureState, sessionWork } from "@/state/sessions/members/creatures"
import { markOf } from "@/state/waiting/asks"
import WaitingLine from "@/features/waiting/WaitingLine.vue"
import StatusItems from "@/ext/kinds/panels/StatusItems.vue"
import { useSessionWaits } from "@/features/session/model/useSessionWaits"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { studioLink } from "@/state/tabs/studioDoor"

/** The desktop session bar (chrome): status and name, the session tabs fused into the page below, who waits for the user while the chat is not shown, the status items of extensions, stop. While its machine is away the session cannot be stopped. */
defineEmits(["stop"])

const ctx = useSessionV2()
const sessionTitle = useSessionTitle({ target: () => ctx.instanceId.value, given: () => [ctx.instance.value?.config_name] })
const t = useV2T()
const { asks, left } = useSessionWaits(ctx)

function answer(ask) {
  ctx.setTab("chat")
  ctx.chat.openTab(ask.tab || tabKeyFor(ask.who, ctx.chat._rootSourceName))
}
const STATUSES = new Set(["running", "away"])
const status = computed(() => ctx.instance.value?.status)
const away = computed(() => status.value === "away")
const state = computed(() => markOf(creatureState(STATUSES.has(status.value) && !allStopped(ctx.instance.value) ? status.value : "stopped", sessionWork(ctx.chat)), { waits: asks.value.length > 0, asked: left.value.length > 0 }))
const name = sessionTitle.name
const config = computed(() => besideSoleName(ctx.instance.value, name.value))
const sole = computed(() => {
  const { creatures = [] } = ctx.instance.value || {}
  return creatures.length === 1 ? creatures[0] : null
})
const barEl = ref(null)
const nameEl = ref(null)
const tabsEl = ref(null)
// Who waits is told while the chat is not shown: the sign and some words of it.
const told = computed(() => ctx.tab.value !== "chat" && asks.value.length + left.value.length > 0)
const WAITS = 9
const roomy = useTabRoom({ bar: barEl, more: () => (told.value ? WAITS : 0), name: computed(() => nameEl.value?.$el), tabs: computed(() => tabsEl.value?.$el) })
</script>
