<template>
  <div v-if="paths.length" class="kt-v2-line kt-tap mt-2 mb-1 border rounded-xl overflow-hidden" data-test="turn-files">
    <div class="kt-v2-line min-h-10 px-3.5 flex items-center gap-2 border-b text-[13px] font-semibold text-warm-600 dark:text-warm-400"><span class="i-carbon-document-multiple-01 text-base shrink-0" />{{ t(paths.length === 1 ? "touch.files.turnOne" : "touch.files.turn", { n: paths.length }) }}</div>
    <button v-for="(path, i) in shown" :key="path" type="button" class="kt-v2-line w-full min-h-[52px] flex items-center gap-2 px-3.5 py-1.5 border-x-0 border-b-0 text-left active:bg-warm-200/60 dark:active:bg-warm-800" :class="i ? 'border-t' : 'border-t-0'" :data-test="`turn-file-${i}`" @click="open(i)">
      <span class="flex-1 min-w-0">
        <span class="block truncate text-[15px] leading-[20px] text-warm-800 dark:text-warm-100">{{ nameOf(path) }}</span>
        <span v-if="folderOf(path)" class="block truncate font-mono text-[12.5px] leading-[17px] text-warm-600 dark:text-warm-400" dir="rtl"
          ><bdi>{{ folderOf(path) }}</bdi></span
        >
      </span>
      <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
    </button>
    <button v-if="paths.length > shown.length" type="button" class="kt-v2-line w-full min-h-11 px-3.5 border-x-0 border-b-0 border-t text-left text-sm font-medium text-iolite dark:text-iolite-light active:bg-warm-200/60 dark:active:bg-warm-800" data-test="turn-files-all" @click="all = true">{{ t("touch.files.showAll", { n: paths.length }) }}</button>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { creatureNameFor } from "@/components/session-v2/model/creatureKeys"
import { useSessionV2 } from "@/components/session-v2/model/sessionContext"
import { baseName } from "@/components/session-v2/model/workspace/languageOf"
import { pathBelow, turnPaths } from "@/components/session-v2/touch/files/changes"
import { useI18n } from "@/utils/i18n"

/** The files that the turn ending at message `index` wrote; a row opens the file's change. */
const props = defineProps({
  messages: { type: Array, required: true },
  index: { type: Number, required: true },
})

const FEW = 4

const ctx = useSessionV2()
const { t } = useI18n()
const all = ref(false)

const creature = computed(() => creatureNameFor(ctx.chat.activeTab, ctx.chat._rootSourceName) || "")
const pwd = computed(() => {
  const instance = ctx.instance.value
  return (instance?.creatures || []).find((c) => c.name === creature.value)?.pwd || instance?.pwd || ""
})
const paths = computed(() => turnPaths(props.messages, props.index, pwd.value))
const shown = computed(() => (all.value || paths.value.length <= FEW ? paths.value : paths.value.slice(0, FEW - 1)))

const nameOf = (path) => baseName(path)
const folderOf = (path) => pathBelow(pwd.value, path).split("/").slice(0, -1).join("/")

function open(at) {
  const list = paths.value.map((path) => ({ path, creature: creature.value }))
  ctx.openSide("diff", { ...list[at], list, at })
}
</script>
