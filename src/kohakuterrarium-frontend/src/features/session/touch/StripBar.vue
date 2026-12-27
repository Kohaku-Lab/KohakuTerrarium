<template>
  <div class="kt-tap kt-v2-chrome shrink-0 flex items-stretch min-w-0" :class="[top ? 'h-11 flex-[1.8] mr-1.5' : 'h-[46px]', tabs.length < 2 ? 'kt-row' : '']" data-bottom-bar data-test="strip" @mousedown.prevent>
    <button type="button" class="kt-strip-jar relative shrink-0 min-w-[58px] flex items-center gap-1.5 pl-[var(--kt-side,1rem)] pr-2.5 text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="t('touch.session.inside')" data-test="strip-jar" data-control="session.inside" @click="ctx.openSheet('inside')">
      <SessionJar small :creatures="creatures" :waiting="waiting" />
      <span v-if="jobCount" class="font-mono text-[13px] text-aquamarine-shadow dark:text-aquamarine-light" data-test="strip-jobs">{{ jobCount }}</span>
      <span v-else class="i-carbon-chevron-down text-xs text-warm-400" />
    </button>
    <button v-if="tabs.length < 2" type="button" class="flex-1 min-w-0 flex items-center gap-2 pl-3 pr-4 text-left text-[13.5px] text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" data-test="strip-now" @click="job ? ctx.openWidget('jobs') : ctx.openSheet('inside')">
      <template v-if="job">
        <span class="i-carbon-circle-dash animate-spin text-aquamarine shrink-0" /><span class="flex-1 min-w-0 truncate font-mono text-[12.5px]">{{ toolName(job.name) || job.id }}</span
        ><span class="shrink-0 font-mono text-[12.5px]">{{ elapsed }}</span>
      </template>
      <span v-else class="flex-1 min-w-0 truncate">{{ t("touch.session.noJobs") }}</span>
    </button>
    <StripTabs v-else :tabs="tabs" :top="top" @pick="(row) => chat.openTab(row.key)" @hold="about" />
    <button v-if="hasScreen" type="button" class="shrink-0 w-12 flex items-center justify-center text-lg text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="vt('side.screen.title')" data-test="strip-screen" data-control="session.screen" @click="ctx.openSide('screen')"><span class="i-carbon-screen" /></button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { toolName } from "@/features/chat/tools/chatToolGrouping"
import SessionJar from "@/features/history/list/touch/SessionJar.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { screensOf } from "@/state/sessions/members/creatures"
import { useV2T } from "@/platform/i18n/sessionTexts"
import StripTabs from "@/features/chat/who/StripTabs.vue"
import { insideStatus } from "@/features/session/touch/model/inside"
import { shownJob, stripTabs } from "@/features/session/touch/model/strip"
import { useAccessStore } from "@/platform/hosts/access"
import { useI18n } from "@/platform/i18n/i18n"
import { elapsedLabel } from "@/platform/time/elapsedLabel"

/**
 * The strip over a phone's composer: the session in its jar, which opens all
 * that is inside it, then every conversation as a tab hanging from the chat.
 * A session with one conversation shows its running job instead. A held tab
 * tells about the creature. A creature with a screen adds the way to it at the
 * end. Touching the strip leaves the keyboard open. `top` draws
 * it for a phone on its side, where it stands in the header. `waiting` are the names of the creatures
 * that stand still for the user, `asked` of those with a question left open.
 */
const props = defineProps({ waiting: { type: Array, default: () => [] }, asked: { type: Array, default: () => [] }, top: { type: Boolean, default: false } })

const ctx = useSessionV2()
const chat = ctx.chat
const { t } = useI18n()
const vt = useV2T()
const access = useAccessStore()

const tabs = computed(() => stripTabs(ctx.instance.value, chat, props.waiting, props.asked))
const creatures = computed(() => tabs.value.filter((row) => row.kind === "creature").map((row) => ({ id: row.key, name: row.name, status: insideStatus(row.creature, row.busy) })))
const hasScreen = computed(() => access.isOpen("screen") && screensOf(ctx.instance.value).length > 0)
const jobCount = computed(() => Object.keys(chat.runningJobs || {}).length)
const job = computed(() => shownJob(chat.runningJobs))
// `_jobTick` is the chat store's 1 s clock while jobs run.
const elapsed = computed(() => (void chat._jobTick, elapsedLabel(job.value?.startedAt)))

function about(row) {
  if (row.kind === "creature") ctx.openSheet("agent", { name: row.name })
}
</script>

<style scoped>
.kt-strip-jar::after {
  content: "";
  position: absolute;
  inset: 11px 0 11px auto;
  width: 1px;
  background: var(--v2-line-strong);
}
</style>
