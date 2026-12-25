<template>
  <div class="h-full flex flex-col gap-2 p-2 overflow-auto" data-test="hud">
    <button v-for="session in sessions" :key="session.id" type="button" class="w-full text-left rounded-lg px-2.5 py-2 flex flex-col gap-1 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('hud.open', { name: session.name })" data-hud-session @click="open(session.id)">
      <span class="flex items-center gap-2 min-w-0">
        <span class="w-2 h-2 rounded-full shrink-0" :class="session.running ? 'bg-aquamarine' : 'bg-warm-400'" />
        <span class="kt-text-body font-medium truncate flex-1 min-w-0">{{ session.name }}</span>
        <span class="kt-text-caption font-mono text-warm-500 shrink-0">{{ formatTokens(session.tokens) }}</span>
      </span>
      <span v-for="creature in session.creatures" :key="creature.name" class="pl-4 flex items-center gap-2 min-w-0 kt-text-caption text-warm-600 dark:text-warm-300" data-hud-creature>
        <span class="w-1.5 h-1.5 rounded-full shrink-0" :class="creature.running ? 'bg-aquamarine' : 'bg-warm-300 dark:bg-warm-600'" />
        <span class="truncate flex-1 min-w-0">{{ creature.name }}</span>
        <span class="font-mono text-warm-500 shrink-0">{{ formatTokens(creature.tokens) }}</span>
      </span>
    </button>
    <p v-if="loaded && !sessions.length" class="kt-text-caption text-warm-500 text-center py-6" data-hud-empty>{{ t("hud.empty") }}</p>
    <p v-if="failed" class="kt-text-caption text-coral text-center" data-hud-error>{{ t("hud.failed") }}</p>
  </div>
</template>

<script setup>
import { computed, inject, onBeforeUnmount, onMounted, ref } from "vue"

import { formatTokens } from "@/platform/cost/usage"
import { hudRows, sessionsToFetch } from "@/ext/hud/hudModel"
import { OVERLAY_MODE_INJECT_KEY } from "@/ext/kinds/keys"
import { openSessionScope } from "@/features/attention/attentionNavigation"
import { sessionAPI } from "@/platform/api/api"
import { focusSession } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"
import { createChangePoller, sessionKind } from "@/platform/ws/serverChanges/poller"

/** Running sessions with their creatures and token counts; a click shows the session. */
const POLL_MS = 4000
const { t } = useI18n()
const inWindow = inject(OVERLAY_MODE_INJECT_KEY, "app") === "window"

const details = ref(new Map())
const sessions = computed(() => hudRows([...details.value.values()]))
const loaded = ref(false)
const failed = ref(false)
let closed = false
// Session id → what follows its creatures and tokens.
const followed = new Map()

const read = (id) => sessionAPI.getActive(id).catch(() => null)

async function refresh() {
  try {
    const ids = sessionsToFetch(await sessionAPI.listActive()).map((entry) => entry.session_id)
    details.value = new Map(await Promise.all(ids.map(async (id) => [id, await read(id)])))
    failed.value = false
    if (!closed) follow(ids)
  } catch {
    failed.value = true
  }
  loaded.value = true
  return !failed.value
}

function follow(ids) {
  for (const [id, poller] of followed) {
    if (ids.includes(id)) continue
    poller.stop()
    followed.delete(id)
  }
  for (const id of ids) {
    if (followed.has(id)) continue
    const poller = createChangePoller(sessionKind(id), () => again(id), POLL_MS)
    followed.set(id, poller)
    poller.start()
  }
}

async function again(id) {
  const detail = await read(id)
  if (detail && details.value.has(id)) details.value.set(id, detail)
  return Boolean(detail)
}

function open(id) {
  if (inWindow) void focusSession(id)
  else openSessionScope(id)
}

const poller = createChangePoller("active_sessions", refresh, POLL_MS, { immediate: true })
onMounted(poller.start)
onBeforeUnmount(() => {
  closed = true
  poller.stop()
  follow([])
})
</script>
