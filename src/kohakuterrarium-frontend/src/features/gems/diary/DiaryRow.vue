<template>
  <li class="kt-v2-line border-b last:border-b-0 py-2.5 grid grid-cols-[3.25rem_1fr] gap-x-3" :data-test="quiet ? 'diary-quiet' : 'diary-wake'">
    <time v-if="!many" class="pt-px font-mono kt-text-body leading-[1.3125rem] tabular-nums text-warm-600 dark:text-warm-400">{{ clockTime(entry.started) }}</time>
    <QuietRow v-if="quiet" :row="quiet" :class="many ? 'col-span-2' : ''" />
    <div v-else class="min-w-0 kt-text-body leading-[1.3125rem] text-warm-800 dark:text-warm-100 break-words">
      <template v-if="entry.outcome === 'done'">
        <div v-for="one in done.told" :key="one.result" class="font-medium" data-test="diary-told">
          <span v-if="unopened.has(one.result)" class="float-left mr-1.5 px-1.5 rounded-full kt-text-caption font-medium text-sage-ink bg-sage/15">{{ t("gems.diary.new") }}</span>
          <MarkdownRenderer :content="one.text" breaks :can-pin="false" />
        </div>
        <ul v-if="files.length" class="m-0 mt-1.5 p-0 list-none flex flex-wrap gap-1.5">
          <li v-for="path in files" :key="path" class="max-w-full">
            <button type="button" :class="CHIP" :title="path" data-test="diary-file" @click="$emit('file', path)">
              <span class="i-carbon-download shrink-0" /><span class="truncate">{{ nameOf(path) }}</span>
            </button>
          </li>
        </ul>
        <MarkdownRenderer v-if="entry.said && (!done.told.length || open)" :class="done.told.length ? 'mt-1 text-warm-600 dark:text-warm-400' : ''" :content="entry.said" breaks :can-pin="false" />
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
      <ul v-if="(open || bare) && done.others.length" class="m-0 mt-1.5 first:mt-0 pl-4 kt-text-caption text-warm-600 dark:text-warm-400">
        <li v-for="(one, i) in done.others" :key="i">{{ deedText(one) }}</li>
      </ul>
      <button type="button" class="kt-tap-around mt-1 flex items-center gap-1 text-left kt-text-caption text-warm-600 dark:text-warm-400 hover:text-warm-800 dark:hover:text-warm-200" :aria-expanded="open" data-test="diary-more" @click="open = !open">
        <span class="min-w-0"
          >{{ why }}<span v-if="open" class="tabular-nums">{{ took }}</span></span
        ><span :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" class="shrink-0" />
      </button>
    </div>
  </li>
</template>

<script setup>
import { computed, ref } from "vue"

import MarkdownRenderer from "@/features/chat/markdown/MarkdownRenderer.vue"
import QuietRow from "@/features/gems/diary/QuietRow.vue"
import { deeds, nameOf, troubleText } from "@/features/gems/model/diary"
import { whyText } from "@/features/gems/model/why"
import { changeKey } from "@/features/symbionts/model/changeWords"
import { clockTime } from "@/platform/time/clockTime"
import { changedText } from "@/features/settings/changed/changedText"
import { useI18n } from "@/platform/i18n/i18n"

/** One entry of the diary: what a wake or a conversation told or did, its sessions and its reason; or several wakes that found nothing. */
const props = defineProps({
  entry: { type: Object, required: true },
  // `{quiet, days}` of the diary: the wakes that found nothing.
  quiet: { type: Object, default: null },
  unopened: { type: Set, required: true },
})
// `file` brings the path of a file that was sent along.
defineEmits(["open", "file"])

const CHIP = "kt-tap-around kt-v2-card kt-v2-b max-w-full h-7 px-2.5 !rounded-full border flex items-center gap-1.5 kt-text-caption text-iolite hover:border-iolite/50"

const { t } = useI18n()
const open = ref(false)
const done = computed(() => deeds(props.entry))
const files = computed(() => [...new Set(done.value.told.flatMap((one) => one.files || []))])
const why = computed(() => props.entry.why.map((one) => whyText(one, t)).join(t("gems.diary.and")))
/** Whether its small deeds are all there is to show. */
const bare = computed(() => props.entry.outcome === "done" && !props.entry.said && !["told", "sessions", "set"].some((kind) => done.value[kind].length))
/** How long it took and what it read and wrote. */
const took = computed(() => {
  const { in: read = 0, out = 0 } = props.entry.tokens || {}
  if (!read && !out) return ""
  const minutes = Math.max(1, Math.round((props.entry.ended - props.entry.started) / 60))
  return ` · ${t("gems.diary.took", { minutes, tokens: `${Math.round((read + out) / 1000)}k` })}`
})
const many = computed(() => props.quiet?.quiet.length > 1)

const KNOWN = ["noted", "finished", "wrote", "answered", "point"]
function deedText(one) {
  const where = one.title || one.session || ""
  if (KNOWN.includes(one.do)) return t(`gems.did.${one.do}`, { what: one.text || "", where })
  if (changeKey(one)) {
    const what = t(`symbionts.${changeKey(one)}`, { ...one, who: one.creature || "" })
    return where === one.creature ? what : `${where} · ${what}`
  }
  return t("gems.did.changed", { what: [one.do, one.place].filter(Boolean).join(" "), where })
}
</script>
