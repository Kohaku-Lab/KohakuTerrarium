<template>
  <TouchPage :title="baseName(payload.path)" :sub="sub" :scroll="false" test-id="file-page" @back="$emit('back')">
    <template #actions>
      <TextSizeButton v-if="view?.isText" place="fileText" :class="ACTION" class="text-lg" />
      <button v-if="view?.isCode" type="button" :class="[ACTION, wrap ? '!text-iolite dark:!text-iolite-light' : '']" :aria-pressed="wrap" :aria-label="t('touch.files.wrap')" data-test="file-wrap" @click="wrap = !wrap"><span class="i-carbon-text-wrap text-lg" /></button>
      <button v-if="view?.canToggle" type="button" :class="ACTION" :aria-label="t(view.source ? 'touch.files.preview' : 'touch.files.source')" data-test="file-source" @click="view.toggleSource()"><span class="text-lg" :class="view.source ? 'i-carbon-view' : 'i-carbon-code'" /></button>
      <button type="button" :class="ACTION" :aria-label="t('touch.files.reload')" data-test="file-reload" @click="view?.load()"><span class="i-carbon-renew text-lg" /></button>
    </template>
    <FileSide ref="view" bare class="flex-1 min-h-0" :payload="payload" :wrap="wrap" :chosen="chosen" @tap="choose" />
    <SayAbout v-if="chosen" class="kt-v2-chrome kt-v2-line shrink-0 border-t !px-3 pt-2" @say="say" />
    <footer v-if="chosen" :class="FOOT" class="gap-1 !border-t-0" data-test="file-ask-bar">
      <button type="button" class="flex-1 min-w-0 h-12 px-3 rounded-xl bg-iolite text-white active:bg-iolite-shadow flex flex-col items-center justify-center" data-test="file-ask-lines" @click="ask">
        <span class="max-w-full truncate text-[15px] leading-[19px] font-medium">{{ t("reference.askThis") }} · {{ signsShown(placeName(baseName(shown), [chosen.from, chosen.to])) }}</span
        ><span v-if="chosen.from === chosen.to" class="max-w-full truncate text-[12px] leading-[15px] opacity-85">{{ t("reference.tapMore") }}</span>
      </button>
      <button type="button" :class="ACTION" :aria-label="t('common.cancel')" data-test="file-unpick" @click="chosen = null"><span class="i-carbon-close text-xl" /></button>
    </footer>
    <footer v-else :class="FOOT">
      <button v-for="action in actions" :key="action.id" type="button" class="flex-1 min-w-0 h-[52px] rounded-xl flex flex-col items-center justify-center gap-0.5 text-warm-700 dark:text-warm-300 active:bg-warm-200/60 dark:active:bg-warm-800 disabled:opacity-40" :disabled="action.disabled" :aria-label="action.says" :data-test="`file-${action.id}`" @click="action.run">
        <span :class="action.icon" class="text-lg shrink-0" /><span class="max-w-full truncate px-1 text-[12.5px] leading-4">{{ action.label }}</span>
      </button>
    </footer>
  </TouchPage>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed, ref, watch } from "vue"

import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import { placeName } from "@/features/files/reference/fileReference"
import { useAskAbout } from "@/features/files/reference/useAskAbout"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { baseName } from "@/features/files/languageOf"
import FileSide from "@/features/session/side/FileSide.vue"
import SayAbout from "@/features/session/touch/files/SayAbout.vue"
import { fullPath, pathBelow } from "@/features/files/paths"
import { ACTION, FOOT } from "@/features/session/touch/files/look"
import { elsewhere } from "@/state/sessions/members/creatures"
import { isInPhoneFiles, openPhoneFiles } from "@/features/files/phoneFiles"
import { pathEnd } from "@/state/waiting/approval"
import TouchPage from "@/features/phone/TouchPage.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** One file on a page of its own, read-only; copy its path, save it, or ask its creature about it or about tapped lines. `payload` as for `FileSide`. */
const props = defineProps({ payload: { type: Object, required: true } })
defineEmits(["back"])

const ctx = useSessionV2()
const { t } = useI18n()
const about = useAskAbout(ctx)
const view = ref(null)
const wrap = ref(true)

const creature = computed(() => props.payload.scope?.creature || "")
const works = computed(() => (ctx.instance.value?.creatures || []).find((c) => c.name === creature.value))
const pwd = computed(() => works.value?.pwd || ctx.instance.value?.pwd || "")
const shown = computed(() => pathBelow(pwd.value, fullPath(pwd.value, view.value?.fullPath || props.payload.path)))
const linesText = computed(() => {
  const { from, to } = view.value?.place || {}
  if (!from) return ""
  return from === to ? t("touch.files.line", { n: from }) : t("touch.files.lines", { from, to })
})
const sub = computed(() => [linesText.value, pathEnd(shown.value.split("/").slice(0, -1).join("/"))].filter(Boolean).join(" · "))
// The whole path when the Files app of this phone has the file.
const inFiles = computed(() => {
  if (props.payload.machine || elsewhere(works.value)) return ""
  const path = fullPath(pwd.value, view.value?.fullPath || props.payload.path)
  return isInPhoneFiles(path) ? path : ""
})

const actions = computed(() => [{ id: "copy", icon: view.value?.copied ? "i-carbon-checkmark" : "i-carbon-copy", label: t(view.value?.copied ? "touch.files.copied" : "touch.files.copyPath"), run: () => view.value?.copyPath() }, { id: "download", icon: "i-carbon-download", label: t("touch.files.download"), disabled: !view.value?.canDownload, run: () => view.value?.download() }, ...(inFiles.value ? [{ id: "phone-files", icon: "i-carbon-folder", label: t("phoneFiles.short"), says: t("phoneFiles.open"), run: () => openPhoneFiles(t, inFiles.value) }] : []), { id: "ask", icon: "i-carbon-chat", label: t("touch.files.ask"), run: ask }])

// The tapped lines: one, or all up to the next one tapped.
const chosen = ref(null)
function choose(line) {
  const { from, to } = chosen.value || {}
  const more = from && from === to && line !== from
  chosen.value = more ? { from: Math.min(from, line), to: Math.max(from, line) } : { from: line, to: line }
}
watch([() => props.payload, () => view.value?.isCode], () => (chosen.value = null))

const ask = () => about.ask(view.value.fileAt(chosen.value), creature.value)
const say = (text) => about.say(view.value.fileAt(chosen.value), text, creature.value)
</script>
