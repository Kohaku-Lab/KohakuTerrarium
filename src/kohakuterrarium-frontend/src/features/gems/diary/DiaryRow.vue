<template>
  <div class="min-w-0" data-test="diary-wake">
    <button type="button" class="kt-tap-around max-w-full flex items-start gap-1.5 text-left kt-text-caption text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200" :disabled="!entry" :aria-expanded="open" data-test="diary-more" @click="$emit('toggle')">
      <time class="shrink-0 tabular-nums">{{ clockTime(at) }}</time
      ><span class="min-w-0 break-words">{{ reason }}</span
      ><span v-if="entry" :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" class="mt-[0.2em] shrink-0" />
    </button>
    <div v-if="entry" class="mt-1 kt-text-emphasis leading-[1.55] text-warm-800 dark:text-warm-100 break-words">
      <AssistantText v-if="hello" class="mb-2" v-bind="says" :ui-store="uiStore" :ui-address="uiAddress" :content="hello" data-test="diary-hello" @say="$emit('say', $event)" />
      <template v-if="entry.outcome === 'done'">
        <div v-for="one in told" :key="one.result" :data-test="`diary-${one.do}`">
          <span v-if="unopened.has(one.result)" class="float-left mr-1.5 px-1.5 rounded-full kt-text-caption font-medium text-sage-ink bg-sage/15">{{ t("gems.diary.new") }}</span>
          <AssistantText v-bind="says" :content="one.text" @say="$emit('say', $event)" />
        </div>
        <ul v-if="files.length" class="m-0 mt-1.5 p-0 list-none flex flex-wrap gap-1.5">
          <li v-for="path in files" :key="path" class="max-w-full">
            <button type="button" :class="CHIP" :title="path" data-test="diary-file" @click="$emit('file', path)">
              <span class="i-carbon-download shrink-0" /><span class="truncate">{{ nameOf(path) }}</span>
            </button>
          </li>
        </ul>
        <AssistantText v-if="entry.said && !steps && (isNews || open)" v-bind="says" :ui-store="uiStore" :ui-address="uiAddress" :class="[told.length && 'mt-2', !isNews && 'text-warm-600 dark:text-warm-400']" :content="last || entry.said" data-test="diary-said" @say="$emit('say', $event)" />
      </template>
      <p v-else-if="entry.outcome === 'interrupted'" class="m-0 text-warm-600 dark:text-warm-400">{{ t("gems.diary.stopped") }}</p>
      <p v-else class="m-0">
        <span class="i-carbon-warning-alt text-coral mr-1.5" />{{ t("gems.diary.failed") }}<span v-if="open" class="block font-mono kt-text-caption text-warm-600 dark:text-warm-400">{{ troubleText(entry.trouble, t, { whole: true }) }}</span>
      </p>

      <ul v-if="done.sessions.length" class="m-0 mt-1.5 p-0 list-none flex flex-wrap gap-1.5">
        <li v-for="one in done.sessions" :key="one.session" class="max-w-full">
          <button type="button" :class="CHIP" :data-test="`diary-session-${one.session}`" @click="$emit('open', one.session)">
            <span class="i-carbon-chat shrink-0" /><span class="truncate">{{ one.title || one.session }}</span>
          </button>
        </li>
      </ul>
      <ul v-if="done.set.length" class="m-0 mt-1.5 first:mt-0 p-0 list-none kt-text-caption">
        <li v-for="(one, i) in done.set" :key="i">
          <a :href="`/?open=${one.page}`" class="kt-tap-around text-warm-600 dark:text-warm-400 hover:underline" data-test="diary-set"><span class="i-carbon-settings-adjust mr-1.5" />{{ t("gems.did.set", { what: changedText(one, t) }) }}</a>
        </li>
      </ul>
      <ul v-if="(open || bare) && others.length" class="m-0 mt-1.5 first:mt-0 pl-4 kt-text-caption text-warm-600 dark:text-warm-400">
        <li v-for="one in others" :key="one">{{ one }}</li>
      </ul>
      <WakeCost v-if="open" class="mt-1" :entry="entry" />
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import AssistantText from "@/features/chat/message/row/AssistantText.vue"
import WakeCost from "@/features/gems/diary/WakeCost.vue"
import { deeds, nameOf } from "@/features/gems/model/diary"
import { troubleText, whyText } from "@/state/gems/why"
import { changeKey } from "@/features/symbionts/model/changeWords"
import { clockTime } from "@/platform/time/clockTime"
import { changedText } from "@/state/settings/changedText"
import { useI18n } from "@/platform/i18n/i18n"

/** One wake of a Gems: when and why, and once it is over what it told or did, its sessions and, open, all of it and its cost. */
const props = defineProps({
  // Its entry of the diary; null while it runs.
  entry: { type: Object, default: null },
  at: { type: Number, required: true },
  why: { type: Array, required: true },
  open: { type: Boolean, default: false },
  // Its steps, with its last words, stand below it.
  steps: { type: Boolean, default: false },
  // What it said before it did anything.
  hello: { type: String, default: "" },
  // All of its last words, of which the diary keeps the beginning.
  last: { type: String, default: "" },
  // Where the choices in its hello and its last words are kept, as `AssistantText` takes them.
  uiStore: { type: Object, default: null },
  uiAddress: { type: Object, default: null },
  // Why a button in its words can say nothing here.
  sayBlocked: { type: String, default: "" },
  // Its questions stand below it as cards.
  asks: { type: Boolean, default: false },
  unopened: { type: Set, default: () => new Set() },
})
// `file` brings the path of a file that was sent along, `say` what a button in its words says to it.
defineEmits(["toggle", "open", "file", "say"])

const CHIP = "kt-tap-around kt-v2-card kt-v2-b max-w-full h-7 px-2.5 !rounded-full border flex items-center gap-1.5 kt-text-caption text-iolite hover:border-iolite/50"
const NOTHING = { told: [], asked: [], sessions: [], set: [], others: [] }

const { t } = useI18n()
const says = computed(() => ({ answers: true, breaks: true, canPin: false, sayBlocked: props.sayBlocked }))
const done = computed(() => (props.entry ? deeds(props.entry) : NOTHING))
const told = computed(() => [...done.value.told, ...(props.asks ? [] : done.value.asked)])
/** Whether its last words say more than what it told before them. */
const isNews = computed(() => !props.entry.repeats && !props.hello.startsWith(props.entry.said))
const files = computed(() => [...new Set(done.value.told.flatMap((one) => one.files || []))])
const reason = computed(() => props.why.map((one) => whyText(one, t)).join(t("gems.diary.and")))
const others = computed(() => [...new Set(done.value.others.map(deedText))])
/** Whether its small deeds are all there is to show. */
const bare = computed(() => props.entry.outcome === "done" && !props.entry.said && !["told", "asked", "sessions", "set"].some((kind) => done.value[kind].length))

const KNOWN = ["noted", "dropped", "finished", "wrote", "answered", "point"]
function deedText(one) {
  const where = one.title || one.session || ""
  const kind = one.do === "noted" && one.state === "dropped" ? "dropped" : one.do
  if (KNOWN.includes(kind)) return t(`gems.did.${kind}`, { what: one.text || "", where })
  if (changeKey(one)) {
    const what = t(`symbionts.${changeKey(one)}`, { ...one, who: one.creature || "" })
    return where === one.creature ? what : `${where} · ${what}`
  }
  return t("gems.did.changed", { what: [one.do, one.place].filter(Boolean).join(" "), where })
}
</script>
