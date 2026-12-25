<template>
  <div v-if="paths.length" class="kt-v2-line kt-tap mt-2 mb-1 border rounded-xl overflow-hidden" data-test="turn-files">
    <div class="kt-v2-line min-h-10 px-3.5 flex items-center gap-2 border-b text-[13px] font-semibold text-warm-600 dark:text-warm-400"><span class="i-carbon-document-multiple-01 text-base shrink-0" />{{ t(paths.length === 1 ? "touch.files.turnOne" : "touch.files.turn", { n: paths.length }) }}</div>
    <div v-for="(path, i) in shown" :key="path" class="kt-v2-line flex items-center" :class="i ? 'border-t' : ''">
      <button type="button" class="flex-1 min-w-0 min-h-[52px] flex items-center gap-2 pl-3.5 pr-2 py-1.5 text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`turn-file-${i}`" @click="open(i)">
        <span class="flex-1 min-w-0">
          <span class="block truncate text-[15px] leading-[20px] text-warm-800 dark:text-warm-100">{{ nameOf(path) }}</span>
          <span v-if="folderOf(path)" class="block truncate font-mono text-[12.5px] leading-[17px] text-warm-600 dark:text-warm-400" dir="rtl"
            ><bdi>{{ folderOf(path) }}</bdi></span
          >
        </span>
        <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
      </button>
      <UndoButton v-if="paths.length > 1" :host="host" :items="itemsOf(path)" @problem="problem = $event" />
    </div>
    <button v-if="paths.length > shown.length" type="button" class="kt-v2-line w-full min-h-11 px-3.5 border-x-0 border-b-0 border-t text-left text-sm font-medium text-iolite dark:text-iolite-light active:bg-warm-200/60 dark:active:bg-warm-800" data-test="turn-files-all" @click="all = true">{{ t("touch.files.showAll", { n: paths.length }) }}</button>
    <p v-if="problem" class="kt-v2-line m-0 px-3.5 py-2.5 border-t text-[13px] leading-[19px] text-[color:var(--kg-ink-amber)]" role="status" data-test="turn-files-problem">{{ problem }}</p>
    <div v-if="changed" class="kt-v2-line min-h-12 flex items-center gap-2 px-1.5 border-t">
      <UndoButton :host="host" :items="items" :label="t('change.undoTurn')" @problem="problem = $event" />
      <ChangeCounts :counts="counts" />
    </div>
    <CommandsStay v-if="changed" :commands="turn.commands" class="px-3.5 pb-2.5 text-[13px] leading-[19px]" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import ChangeCounts from "@/features/chat/tools/change/ChangeCounts.vue"
import UndoButton from "@/features/chat/tools/change/UndoButton.vue"
import { useChangeHost } from "@/features/chat/tools/change/changeHost"
import { placesOf } from "@/features/chat/tools/change/changeHunks"
import CommandsStay from "@/features/session/chat/CommandsStay.vue"
import { useTurnChanges } from "@/features/session/model/changes/useTurnChanges"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { baseName } from "@/features/session/model/workspace/languageOf"
import { turnPaths } from "@/features/session/touch/files/changes"
import { pathBelow, pathKey } from "@/features/session/model/files/paths"
import { useI18n } from "@/platform/i18n/i18n"

/** The files that the turn ending at message `index` wrote; a row opens the file's change, and each file or the whole turn can be taken back. */
const props = defineProps({
  messages: { type: Array, required: true },
  index: { type: Number, required: true },
  creature: { type: String, required: true },
})

const FEW = 4

const ctx = useSessionV2()
const { t } = useI18n()
const all = ref(false)

const host = useChangeHost()
const problem = ref("")
const { turn, items, counts, pwd } = useTurnChanges(props, host)
// A file may be written again just as it was.
const changed = computed(() => counts.value.added + counts.value.removed > 0 || items.value.some(({ change }) => placesOf(change).length))
// Sessions from before changes were kept name only the paths.
const paths = computed(() => {
  const named = turnPaths(props.messages, props.index, pwd.value)
  const known = new Set(named.map(pathKey))
  return [...named, ...turn.value.files.map((file) => file.path).filter((path) => !known.has(pathKey(path)))]
})
const itemsOf = (path) => turn.value.files.find((file) => pathKey(file.path) === pathKey(path))?.items || []
const shown = computed(() => (all.value || paths.value.length <= FEW ? paths.value : paths.value.slice(0, FEW - 1)))

const nameOf = (path) => baseName(path)
const folderOf = (path) => pathBelow(pwd.value, path).split("/").slice(0, -1).join("/")

function open(at) {
  const list = paths.value.map((path) => ({ path, creature: props.creature }))
  ctx.openSide("diff", { ...list[at], list, at })
}
</script>
