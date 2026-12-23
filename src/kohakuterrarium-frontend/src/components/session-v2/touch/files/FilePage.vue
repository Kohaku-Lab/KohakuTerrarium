<template>
  <TouchPage :title="baseName(payload.path)" :sub="sub" :scroll="false" test-id="file-page" @back="$emit('back')">
    <template #actions>
      <button v-if="view?.isCode" type="button" :class="[ACTION, wrap ? '!text-iolite dark:!text-iolite-light' : '']" :aria-pressed="wrap" :aria-label="t('touch.files.wrap')" data-test="file-wrap" @click="wrap = !wrap"><span class="i-carbon-text-wrap text-lg" /></button>
      <button v-if="view?.canToggle" type="button" :class="ACTION" :aria-label="t(view.source ? 'touch.files.preview' : 'touch.files.source')" data-test="file-source" @click="view.toggleSource()"><span class="text-lg" :class="view.source ? 'i-carbon-view' : 'i-carbon-code'" /></button>
      <button type="button" :class="ACTION" :aria-label="t('touch.files.reload')" data-test="file-reload" @click="view?.load()"><span class="i-carbon-renew text-lg" /></button>
    </template>
    <FileSide ref="view" bare class="flex-1 min-h-0" :payload="payload" :wrap="wrap" />
    <footer :class="FOOT">
      <button v-for="action in actions" :key="action.id" type="button" class="flex-1 min-w-0 h-[52px] rounded-xl flex flex-col items-center justify-center gap-0.5 text-warm-700 dark:text-warm-300 active:bg-warm-200/60 dark:active:bg-warm-800 disabled:opacity-40" :disabled="action.disabled" :data-test="`file-${action.id}`" @click="action.run">
        <span :class="action.icon" class="text-lg shrink-0" /><span class="max-w-full truncate px-1 text-[12.5px] leading-4">{{ action.label }}</span>
      </button>
    </footer>
  </TouchPage>
</template>

<script setup>
import { computed, ref } from "vue"

import { useSessionV2 } from "@/components/session-v2/model/sessionContext"
import { baseName } from "@/components/session-v2/model/workspace/languageOf"
import FileSide from "@/components/session-v2/side/FileSide.vue"
import { fullPath, pathBelow } from "@/components/session-v2/touch/files/changes"
import { ACTION, FOOT } from "@/components/session-v2/touch/files/look"
import { useWriteInChat } from "@/components/session-v2/touch/files/useWriteInChat"
import { pathEnd } from "@/components/shell/touch/waiting/approval"
import TouchPage from "@/components/shell/touch/TouchPage.vue"
import { formatDroppedPaths } from "@/composables/useDesktopFileDrop"
import { useI18n } from "@/utils/i18n"

/** One file on a page of its own, read-only; copy its path, save it, or ask its creature about it. `payload` as for `FileSide`. */
const props = defineProps({ payload: { type: Object, required: true } })
defineEmits(["back"])

const ctx = useSessionV2()
const { t } = useI18n()
const writeInChat = useWriteInChat(ctx)
const view = ref(null)
const wrap = ref(true)

const creature = computed(() => props.payload.scope?.creature || "")
const pwd = computed(() => (ctx.instance.value?.creatures || []).find((c) => c.name === creature.value)?.pwd || ctx.instance.value?.pwd || "")
const shown = computed(() => pathBelow(pwd.value, fullPath(pwd.value, view.value?.fullPath || props.payload.path)))
const sub = computed(() => [props.payload.line ? t(props.payload.endLine ? "touch.files.lines" : "touch.files.line", { n: props.payload.line, from: props.payload.line, to: props.payload.endLine }) : "", pathEnd(shown.value.split("/").slice(0, -1).join("/"))].filter(Boolean).join(" · "))

const actions = computed(() => [
  { id: "copy", icon: view.value?.copied ? "i-carbon-checkmark" : "i-carbon-copy", label: t(view.value?.copied ? "touch.files.copied" : "touch.files.copyPath"), run: () => view.value?.copyPath() },
  { id: "download", icon: "i-carbon-download", label: t("touch.files.download"), disabled: !view.value?.canDownload, run: () => view.value?.download() },
  { id: "ask", icon: "i-carbon-chat", label: t("touch.files.ask"), run: ask },
])

const ask = () => writeInChat(`${formatDroppedPaths([shown.value])} `, creature.value)
</script>
