<template>
  <section v-if="view" class="relative kt-v2 kt-v2-chrome kt-v2-line kt-tap shrink-0 border-b px-4 py-2.5 max-sm:py-2 flex flex-col gap-2 max-sm:gap-1.5 max-h-[60%] overflow-y-auto" :aria-label="view.texts.title.text" data-test="lesson-bar">
    <template v-if="lesson">
      <button v-if="isCompact && !(lesson.done && lesson.last)" type="button" class="absolute top-0 right-1 w-10 h-10 flex items-center justify-center bg-transparent border-none text-warm-500" :aria-label="view.texts.leave.text" :disabled="busy" data-test="lesson-leave" @click="leave"><span class="i-carbon-close" /></button>
      <div class="flex items-start gap-x-4 gap-y-2 flex-wrap">
        <div class="flex-1 min-w-[15rem]">
          <h2 class="m-0 flex items-center gap-2 max-sm:pr-8 kt-text-body font-semibold text-warm-800 dark:text-warm-100" data-test="lesson-title">
            <span class="flex gap-1" aria-hidden="true"><i v-for="n in lesson.total" :key="n" class="w-4 h-1 rounded-full" :class="n < lesson.number || (n === lesson.number && lesson.done) ? 'bg-sage' : n === lesson.number ? 'bg-iolite-mark' : 'bg-warm-300 dark:bg-warm-600'" /></span>
            {{ lesson.number }}/{{ lesson.total }} {{ lesson.title.text }}
          </h2>
          <p class="m-0 mt-1 kt-text-caption leading-5 text-warm-600 dark:text-warm-300">{{ lesson.say.text }}</p>
        </div>
        <div class="flex flex-wrap items-center gap-2 max-sm:w-full">
          <button v-if="!lesson.done" type="button" :class="PRIMARY" :disabled="busy || working" data-test="lesson-act" @click="act"><span v-if="busy || (working && !stopped)" class="i-carbon-circle-dash animate-spin" />{{ working && stopped ? t("chat.processingAsk") : lesson.action.text }}</button>
          <button type="button" :class="lesson.done ? PRIMARY : SECONDARY" :disabled="busy" data-test="lesson-next" @click="next">{{ view.texts[lesson.last ? "finish" : "next"].text }}</button>
          <button v-if="!(lesson.done && lesson.last) && !isCompact" type="button" :class="LINK" :disabled="busy" data-test="lesson-leave" @click="leave">{{ view.texts.leave.text }}</button>
        </div>
      </div>
      <div v-if="card" class="kt-v2-card p-3 max-h-40 overflow-y-auto flex items-start gap-3" data-test="lesson-card">
        <div class="flex-1 min-w-0 kt-text-body leading-5 text-warm-700 dark:text-warm-200">
          <strong>{{ card.title }}</strong>
          <p v-for="line in card.lines" :key="line" class="m-0 break-words">{{ line }}</p>
        </div>
        <button type="button" class="w-9 h-9 shrink-0 flex items-center justify-center bg-transparent border-none text-warm-500" :aria-label="t('common.close')" data-test="lesson-card-close" @click="card = null"><span class="i-carbon-close" /></button>
      </div>
      <p v-if="view.demo_text" class="m-0 kt-text-caption leading-5 text-warm-500" data-test="lesson-demo">
        {{ isCompact ? t("setup.demoShort") : view.demo_text.text }} <button type="button" class="p-0 bg-transparent border-none kt-text-body text-iolite dark:text-iolite-light hover:underline" data-test="lesson-connect" @click="connectModel">{{ t("setup.connect") }}</button>
      </p>
    </template>
    <template v-else>
      <h2 class="m-0 kt-text-body font-semibold text-warm-800 dark:text-warm-100">{{ t("setup.after.title") }}</h2>
      <ul class="m-0 p-0 list-none grid gap-2 sm:grid-cols-3" data-test="lesson-after">
        <li v-for="way in ways" :key="way.id" class="kt-v2-card p-3 kt-text-caption leading-5 text-warm-600 dark:text-warm-300" :data-test="`lesson-way-${way.id}`">
          <strong class="block text-warm-800 dark:text-warm-100">{{ t(`setup.after.${way.id}.title`) }}</strong
          >{{ t(`setup.after.${way.id}.detail`) }}
          <button v-if="way.go && !way.closed" type="button" :class="way.id === 'own_folder' ? [PRIMARY, 'mt-2'] : [LINK, 'block -ml-1']" :disabled="busy" :data-test="`lesson-after-${way.id}`" @click="way.go()">{{ t(way.label) }}</button>
        </li>
      </ul>
      <div class="sticky -bottom-2.5 -mb-2.5 py-2.5 flex justify-end bg-inherit">
        <button type="button" :class="SECONDARY" data-test="lesson-close" @click="follow(null)">{{ t("common.close") }}</button>
      </div>
    </template>
    <FolderChoice v-model="choosing" @pick="(folder) => run(() => openFirstSession('', folder))" />
    <p v-if="error" :class="ERROR" role="alert" data-test="lesson-error">{{ error }}</p>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"

import { ERROR, LINK, PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import { errorOf, openFirstSession, showPractice } from "@/features/setup/sessions"
import { connectModel, follow, followedReturns, loadSetup, setup } from "@/features/setup/state"
import { leaveFirstMessage } from "@/features/shell/newSession/firstMessage"
import FolderChoice from "@/features/shell/newSession/FolderChoice.vue"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { useDensity } from "@/platform/device/useDensity"
import { useVisibilityInterval } from "@/platform/time/useVisibilityInterval"
import { useChatStore } from "@/features/chat/store/chat"
import { useGemsStore } from "@/features/gems/store/gems"
import { bringsOwnPhone } from "@/features/settings/remote/ownPhone"
import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { holdsTurn } from "@/features/questions/open"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { setupAPI } from "@/features/setup/setupApi"

/**
 * The lesson over the practice session: what it is about, the button that
 * carries out its step, and the next one, which is always offered. After the
 * last lesson it says where to go from here.
 */
const props = defineProps({ instance: { type: Object, required: true } })

const POLL_MS = 1500
const START_MS = 10000

const { t } = useI18n()
const chat = useChatStore()
const tabs = useTabsStore()
const view = ref(null)
const card = ref(null)
const busy = ref(false)
const choosing = ref(false)
const error = ref("")
const lesson = computed(() => view.value?.lesson || null)
const { isCompact } = useDensity()
// A step was sent and the guide has not finished with it; a background job leaves the button free.
const sent = ref(false)
const working = computed(() => sent.value || chat.processing)
// The creature stands still until the user answers it in the chat.
const stopped = computed(() => Object.values(chat.messagesByTab).some((rows) => rows.some(holdsTurn)))
const connected = computed(() => setup.view?.connected && !view.value?.demo)
/** Where to go after the last lesson; `absent` is left out, `closed` is told without its button. */
const ways = computed(() =>
  [
    {
      id: "own_folder",
      label: connected.value ? "setup.chooseFolder" : "setup.connect",
      go: () => (connected.value ? (choosing.value = true) : connectModel({ own: true })),
    },
    // For somebody who is not on a phone.
    { id: "phone", label: "setup.outside", go: () => openSettingsSection("remote"), closed: !useRemoteAccessStore().relevant && !bringsOwnPhone(), absent: isCompact.value },
    { id: "canvas" },
    { id: "gems", label: "setup.after.gems.go", go: () => tabs.openTab({ kind: "gem", id: "gem" }), absent: useGemsStore().missing },
    { id: "agents", label: "setup.after.agents.go", go: () => tabs.openTab({ kind: "symbiont", id: "symbiont" }), absent: useSymbiontsStore().missing },
    { id: "more", label: "setup.library", go: () => tabs.openTab({ kind: "catalog", id: "catalog", view: "browse" }) },
  ].filter((way) => !way.absent),
)
let gone = false
let asked = 0
onBeforeUnmount(() => {
  gone = true
  clearTimeout(patience)
})

/** Keep `next` unless a later answer is here already. */
function show(next, number) {
  if (gone || number < asked) return
  if (next.lesson?.id !== lesson.value?.id) card.value = null
  view.value = next
}

async function refresh() {
  if (busy.value) return
  const number = ++asked
  try {
    show(await setupAPI.tutorial(), number)
  } catch (err) {
    if (!view.value) error.value = errorOf(err)
  }
}

async function run(work) {
  if (busy.value) return
  busy.value = true
  error.value = ""
  try {
    await work()
  } catch (err) {
    error.value = errorOf(err)
  } finally {
    busy.value = false
  }
}

const step = async (action, body) => {
  const number = ++asked
  const next = await setupAPI.tutorialStep(action, body)
  show(next, number)
  return next
}

const act = () =>
  run(async () => {
    const { id: now, step: name } = lesson.value
    // The step of the last lesson stops this session before the answer arrives.
    followedReturns(name === "session")
    const { todo } = await step("act").finally(() => followedReturns(false))
    if (todo.send) {
      chat.openTab(tabKeyFor(todo.creature, chat._rootSourceName))
      leaveFirstMessage(todo.session_id, { text: todo.send })
      wait()
    }
    if (todo.open) {
      card.value = todo.card
      await step("done", { lesson: now })
    }
    if (todo.session_id !== props.instance.id) await showPractice(todo.session_id, props.instance.id)
  })

let patience = 0
/** Hold the button until the turn of the sent message is over, or never began. */
function wait() {
  sent.value = true
  clearTimeout(patience)
  patience = setTimeout(() => (sent.value = false), START_MS)
}
watch(
  () => chat.processing,
  async (processing) => {
    clearTimeout(patience)
    if (processing || !sent.value) return
    await refresh()
    sent.value = false
  },
)

const next = () => run(() => step("next"))

const leave = () =>
  run(async () => {
    await step("leave")
    follow(null)
  })

useVisibilityInterval(refresh, POLL_MS)
refresh()
if (!setup.view) loadSetup()
</script>
