<template>
  <section class="kt-v2-card overflow-hidden" :data-test="`gem-chat-bot-${bot.id}`">
    <header class="min-h-11 px-3 py-1.5 flex items-center gap-2.5 flex-wrap">
      <span class="i-carbon-chat shrink-0 text-warm-500" />
      <span class="flex-1 min-w-32 kt-text-body text-warm-800 dark:text-warm-100"
        ><span class="font-medium">{{ bot.name }}</span> <span :class="HINT">{{ title }}</span></span
      >
      <span class="flex items-center gap-1.5 kt-text-caption" :class="TONE[bot.state]" :data-test="`gem-chat-${bot.state}`"><span class="w-1.5 h-1.5 rounded-full bg-current" />{{ t(`gems.chat.state.${bot.state}`) }}</span>
    </header>
    <div v-if="bot.problems.length" class="px-3 pb-2.5 flex flex-col items-start gap-1">
      <p v-for="problem in bot.problems" :key="problem.text" class="m-0 kt-text-body text-warm-700 dark:text-warm-200 break-words"><MarkedText :text="problemText(problem, app, locale)" /></p>
      <button type="button" :class="LINK" data-test="gem-chat-check" @click="$emit('check')">{{ t("gems.chat.check") }}</button>
    </div>
    <div v-if="bot.pair" class="px-3 pb-2.5 kt-text-body text-warm-700 dark:text-warm-200" data-test="gem-chat-pair">
      {{ t("gems.chat.pair", { name: bot.name }) }} <code class="px-1.5 py-0.5 rounded bg-warm-200/70 dark:bg-warm-800 font-mono select-all">{{ bot.pair.code }}</code>
      <a v-if="bot.pair.url" class="ml-2 text-iolite" :href="bot.pair.url" target="_blank" rel="noopener noreferrer">{{ t("gems.chat.pairLink") }}</a>
      <!-- A scanner needs dark on light, in the dark theme too. -->
      <svg v-if="bot.pair.qr" :viewBox="`0 0 ${bot.pair.qr.size} ${bot.pair.qr.size}`" class="mt-2 block w-36 h-36 rounded-lg bg-white max-md:hidden" role="img" :aria-label="t('gems.chat.pairQr')" shape-rendering="crispEdges" data-test="gem-chat-qr"><path :d="bot.pair.qr.path" fill="#000" /></svg>
    </div>
    <p v-else-if="!bot.places.length" class="m-0 px-3 pb-2.5 kt-text-body text-warm-700 dark:text-warm-200" data-test="gem-chat-write">{{ t("gems.chat.write", { app: title, name: bot.name }) }}</p>
    <p v-if="bot.place_code" class="m-0 px-3 pb-2.5 kt-text-body text-warm-700 dark:text-warm-200" data-test="gem-chat-place-code">
      {{ t("gems.chat.placeCode") }} <code class="px-1.5 py-0.5 rounded bg-warm-200/70 dark:bg-warm-800 font-mono select-all">@{{ bot.name }} {{ bot.place_code }}</code>
    </p>
    <p v-if="app?.catches_up === false" class="m-0 px-3 pb-2.5" :class="HINT" data-test="gem-chat-missed">{{ t("gems.chat.missed", { app: title }) }}</p>
    <ChatPlace v-for="place in bot.places" :key="place.key" :place="place" :app="app" class="kt-v2-line border-t" @change="(values) => $emit('change', place.id, values)" @forget="$emit('forget', place.id)" />
    <footer class="kt-v2-line border-t px-1.5 py-1 flex items-center gap-1">
      <a v-if="bot.invite_url" :class="LINK" :href="bot.invite_url" target="_blank" rel="noopener noreferrer" data-test="gem-chat-invite">{{ t("gems.chat.invite") }}</a>
      <span class="flex-1" />
      <button type="button" class="h-8 px-2 rounded-lg kt-text-body text-warm-600 dark:text-warm-400 hover:bg-warm-300/50 dark:hover:bg-warm-700/50" data-test="gem-chat-disconnect" @click="$emit('disconnect')">{{ t("gems.chat.disconnect") }}</button>
    </footer>
  </section>
</template>

<script setup>
import { computed } from "vue"

import { HINT } from "@/features/gems/setup/words"
import ChatPlace from "@/features/gems/tell/chat/ChatPlace.vue"
import MarkedText from "@/features/gems/tell/chat/MarkedText.vue"
import { problemText } from "@/features/gems/tell/chat/problem"
import { useI18n } from "@/platform/i18n/i18n"

/** One bot: whether it is connected and what is missing, what to do next, and the places where it is written to. */
const props = defineProps({
  bot: { type: Object, required: true },
  // Its chat app; null when no package brings it any more.
  app: { type: Object, default: null },
})
defineEmits(["check", "disconnect", "change", "forget"])

const LINK = "h-8 px-2 rounded-lg inline-flex items-center kt-text-body text-iolite hover:bg-iolite/10 no-underline"
const TONE = { connected: "text-sage-ink", connecting: "text-warm-600 dark:text-warm-400", problem: "text-coral-shadow dark:text-coral-light" }
const { t, locale } = useI18n()
const title = computed(() => props.app?.title || props.bot.app)
</script>
