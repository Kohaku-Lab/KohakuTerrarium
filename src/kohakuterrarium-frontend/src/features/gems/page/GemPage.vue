<template>
  <div ref="rootEl" class="kt-tap kt-v2 kt-v2-canvas kt-pane h-full flex flex-col overflow-hidden" data-test="gem-page">
    <header class="kt-v2-chrome kt-v2-tabbar shrink-0 px-6 tight:px-4 pt-3">
      <div v-if="gem" class="flex items-center gap-3 flex-wrap">
        <GemFace :look="gem.look" :state="gem.state" :gem="gem" :size="44" :figure="72" :class="{ 'mt-4': looksShown }" />
        <div class="flex-1 min-w-40">
          <h1 v-if="!isCompact" class="m-0 truncate kt-text-emphasis leading-[1.375rem] font-semibold text-warm-800 dark:text-warm-100">{{ gem.name }}</h1>
          <p class="m-0 kt-text-body" :class="gem.state === 'working' ? 'text-aquamarine-shadow dark:text-aquamarine-light' : 'text-warm-600 dark:text-warm-400'" data-test="gem-state">{{ stateText }}</p>
          <p v-if="used?.tokens" class="m-0 kt-text-caption text-warm-600 dark:text-warm-400" :title="costNotes" data-test="gem-used">{{ usedText }}</p>
        </div>
        <div v-if="gem.state !== 'elsewhere'" class="flex items-center gap-1 tight:w-full tight:flex-wrap">
          <button type="button" :class="[QUIET, 'tight:flex-auto']" :disabled="gem.state === 'working' || node.isStopped" data-test="gem-wake" @click="wake"><span class="i-carbon-sunrise shrink-0" />{{ t("gems.page.wake") }}</button>
          <button v-if="gem.state === 'resting'" type="button" :class="[QUIET, 'tight:flex-auto']" :disabled="node.isStopped" data-test="gem-end-rest" @click="act(gemsAPI.rest(id, { end: true }))"><span class="i-carbon-sun shrink-0" />{{ t("gems.page.endRest") }}</button>
          <button v-else type="button" :class="[QUIET, 'tight:flex-auto']" :disabled="node.isStopped" data-test="gem-rest" @click="act(gemsAPI.rest(id))"><span class="i-carbon-moon shrink-0" />{{ t("gems.page.rest") }}</button>
          <button type="button" class="h-9 px-3.5 rounded-lg bg-iolite text-white hover:bg-iolite-shadow flex items-center justify-center gap-1.5 kt-text-body font-medium whitespace-nowrap tight:flex-auto disabled:opacity-50" :disabled="node.isStopped" data-test="gem-talk" @click="talk"><span class="i-carbon-chat shrink-0" />{{ t("gems.page.talk") }}</button>
        </div>
      </div>
      <nav class="mt-2 flex" role="tablist" :aria-label="gem?.name || 'Gems'">
        <button v-for="one in views" :key="one" type="button" role="tab" :aria-selected="view === one" class="kt-v2-tab h-9 px-4 kt-text-body" :class="view === one ? 'kt-v2-tab--active text-warm-800 dark:text-warm-100 font-medium' : 'text-warm-600 dark:text-warm-400'" :data-control="{ settings: 'gem.settings' }[one]" :data-test="`gem-view-${one}`" @click="view = one">{{ t(`gems.page.${one}`) }}</button>
      </nav>
    </header>
    <div class="flex-1 min-h-0 flex">
      <div :key="view" data-test="gem-view" class="flex-1 min-w-0 overflow-y-auto overscroll-contain px-6 tight:px-4 py-5">
        <p v-if="error && !serverSilent && !node.isStopped" class="m-0 mb-3 kt-text-body text-coral-shadow dark:text-coral-light break-words" role="alert">{{ error }}</p>
        <p v-if="gem?.failures" class="m-0 mb-3 kt-text-body text-warm-700 dark:text-warm-200" data-test="gem-failed">
          <span class="i-carbon-warning-alt text-coral mr-1.5" />{{ t("gems.page.failed", { when: whenNext(gem.next_wake.at, t, locale.locale), error: troubleText(gem.trouble, t) }) }} <button v-if="auth.mayChangeHost && ['model', 'key', 'address'].includes(gem.trouble?.kind)" type="button" :class="LINK" data-test="gem-connect" @click="connectModel({ from: { kind: 'gem', id: `gem:${id}`, name: gem.name }, then: wake })">{{ t("gems.setup.connect") }}</button>
        </p>
        <OnPhone v-if="gem" class="mb-4 max-w-2xl" />
        <p v-if="gem?.state === 'elsewhere'" class="m-0 kt-text-body text-warm-600 dark:text-warm-400">{{ t("gems.page.elsewhere") }}</p>
        <template v-else-if="gem">
          <GemAsks v-if="view === 'diary'" class="max-w-2xl" :session="gem.session_id" />
          <GemDiary v-if="view === 'diary'" class="max-w-2xl" :entries="entries" :more="more" :working="gem.state === 'working'" :loaded="loaded" :unopened="seenNow" @open="openSession" @file="fetchFile" @older="loadOlder" @watch="talk" />
          <GemWork v-else-if="view === 'list'" :items="work" :soon="soon" v-on="onWork" />
          <GemSettings v-else-if="gem.settings" :gem="gem" :begin-chat="beginChat" @chat-begun="beginChat = false" @save="(draft) => act(gemsAPI.change(id, draft))" @remove="remove" />
        </template>
      </div>
      <aside v-if="!oneColumn && gem && view === 'diary'" class="kt-v2-panel kt-v2-edge w-72 shrink-0 border-l overflow-y-auto px-4 py-5"><GemWork :items="work" :soon="soon" v-on="onWork" /></aside>
    </div>
  </div>
</template>

<script setup>
import { ElMessageBox } from "element-plus"
import { computed, ref, watch } from "vue"

import { formatTokens } from "@/platform/cost/usage"
import { useNarrow } from "@/design/split/useNarrow"
import { useDensity } from "@/platform/device/useDensity"
import { gemsAPI } from "@/state/gems/api"
import { useNodeProcessStore } from "@/state/machines/nodeProcess"
import GemAsks from "@/features/gems/diary/GemAsks.vue"
import GemDiary from "@/features/gems/diary/GemDiary.vue"
import GemFace from "@/features/gems/face/GemFace.vue"
import { looksShown } from "@/features/looks/store/shown"
import { nameOf, troubleText } from "@/features/gems/model/diary"
import { whyText } from "@/state/gems/why"
import { whenNext } from "@/state/gems/times"
import { LINK } from "@/design/settings/formText"
import { connectModel } from "@/state/setup/state"
import GemSettings from "@/features/gems/setup/GemSettings.vue"
import OnPhone from "@/features/gems/stay/OnPhone.vue"
import { useGemsStore } from "@/state/gems/gems"
import { useGem } from "@/features/gems/store/useGem"
import GemWork from "@/features/gems/page/GemWork.vue"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useTabsStore } from "@/state/tabs/tabs"
import { filesAPI } from "@/platform/api/api"
import { costIn } from "@/platform/cost/cost"
import { useCostWords } from "@/platform/cost/costWords"
import { useAuthStore } from "@/platform/hosts/auth"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { saveBlob } from "@/platform/clipboard/clipboardMedia"
import { serverSilent } from "@/platform/ws/serverSilent"
import { useI18n } from "@/platform/i18n/i18n"

/** One Gem: what it does now or when it wakes, its diary, its list and its settings. Talking to it is a session like any other. */
const props = defineProps({ id: { type: String, required: true } })
const emit = defineEmits(["gone"])

const QUIET = "h-9 px-3 tight:px-2 rounded-lg flex items-center justify-center gap-1.5 kt-text-body whitespace-nowrap text-warm-700 dark:text-warm-200 hover:bg-warm-300/50 dark:hover:bg-warm-700/50 disabled:opacity-50"

const { t } = useI18n()
const { isCompact } = useDensity()
const rootEl = ref(null)
const narrow = useNarrow(rootEl, 40)
// What it works at stands beside the diary, or on a page of its own.
const oneColumn = computed(() => isCompact.value || narrow.value)
const locale = useLocaleStore()
const tabs = useTabsStore()
const auth = useAuthStore()
const gems = useGemsStore()
const node = useNodeProcessStore()
const conversations = useConversationsStore()
const { gem, entries, more, work, used, unopened, loaded, error, gone, loadOlder, act, leave, markOpened } = useGem(props.id)

const view = ref("diary")
// Somebody asked for a chat app: the page goes there, once.
const beginChat = ref(false)
watch(
  () => gems.beginChat,
  (asked) => {
    if (asked !== props.id) return
    gems.beginChat = ""
    beginChat.value = true
    view.value = "settings"
  },
  { immediate: true },
)
const views = computed(() => (oneColumn.value ? ["diary", "list", "settings"] : ["diary", "settings"]))
watch(oneColumn, () => views.value.includes(view.value) || (view.value = "diary"))

const stateText = computed(() => {
  if (node.isStopped) return node.nextTry ? t("gems.page.stoppedUntil", { time: node.nextTry }) : t("gems.page.stopped")
  const { state, next_wake: next } = gem.value
  if (state === "working" || state === "elsewhere") return t(`gems.row.${state}`)
  const when = whenNext(next.at, t, locale.locale)
  if (state === "resting") return t("gems.page.resting", { when })
  return t("gems.page.next", { when, why: whyText(next.why, t) })
})

const costWords = useCostWords()
const cost = computed(() => costWords(costIn(used.value, used.value.tokens), 2))
const usedText = computed(() => t("gems.page.used", { days: used.value.days, tokens: formatTokens(used.value.tokens), cost: cost.value.main.text }))
const costNotes = computed(() => cost.value.notes.map((one) => one.text).join(" · ") || undefined)
// A new entry of the list wakes it, unless it rests.
const soon = computed(() => ["working", "waiting"].includes(gem.value?.state) && !node.isStopped)

watch(gone, () => emit("gone"))

// What was new stays marked while the page is open; it counts as seen once it is on the screen.
const seenNow = ref(new Set())
watch([unopened, view], ([ids, shown]) => {
  const fresh = [...ids].filter((one) => !seenNow.value.has(one))
  if (shown !== "diary" || !fresh.length) return
  seenNow.value = new Set([...seenNow.value, ...fresh])
  markOpened(fresh)
})

const onWork = {
  add: async (what, answered) => answered(await act(gemsAPI.addWork(props.id, { what }))),
  change: (item, values) => act(gemsAPI.changeWork(props.id, item, values)),
  remove: (item) => act(gemsAPI.removeWork(props.id, item)),
}

const wake = () => act(gemsAPI.wake(props.id))

async function talk() {
  try {
    const { session_id: session } = await gemsAPI.open(props.id)
    await tabs.openSurface(session, "chat", { config_name: gem.value.name })
  } catch (err) {
    error.value = apiErrorDetail(err)
  }
}

/** Open a session it worked in: the live one, else what was saved of it. */
function openSession(name) {
  const live = conversations.liveRows.find((row) => row.saved_name === name)
  if (live) return conversations.openSurface(live, "chat")
  tabs.openTab({ kind: "session-viewer", id: `session:${name}`, name })
}

/** Save a file it sent along. */
async function fetchFile(path) {
  try {
    saveBlob(await filesAPI.readBlob(path), nameOf(path))
  } catch (err) {
    error.value = apiErrorDetail(err)
  }
}

async function remove() {
  const { name } = gem.value
  try {
    await ElMessageBox.confirm(t("gems.settings.removeHint"), t("gems.settings.remove", { name }), { confirmButtonText: t("gems.settings.remove", { name }), cancelButtonText: t("common.cancel") })
  } catch {
    return
  }
  await leave(gemsAPI.remove(props.id))
}
</script>
