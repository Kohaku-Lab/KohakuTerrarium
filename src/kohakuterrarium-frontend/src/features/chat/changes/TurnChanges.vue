<template>
  <section v-if="files.length" class="kt-v2-line kt-turn-changes" data-test="turn-changes">
    <div class="kt-turn-changes__row">
      <button type="button" class="kt-turn-changes__head" :aria-expanded="open" data-test="turn-changes-toggle" @click="open = !open">
        <span class="i-carbon-document-multiple-01 shrink-0" aria-hidden="true" />
        <span class="truncate">{{ t("change.files", { n: files.length }) }}</span>
        <span v-if="undone" class="shrink-0 text-warm-500" data-test="turn-changes-undone">{{ t("change.undone") }}</span>
        <ChangeCounts v-else :counts="counts" />
        <span class="i-carbon-chevron-down shrink-0 kt-text-micro transition-transform" :class="open ? 'rotate-180' : ''" aria-hidden="true" />
      </button>
      <span v-if="changed && possible && turn.commands.length" class="kt-turn-changes__stays text-warm-600 dark:text-warm-400" data-test="turn-changes-commands" @click="open = !open">
        <span class="whitespace-nowrap">{{ t("change.commandsStay") }}</span>
      </span>
      <span v-if="changed" class="kt-turn-changes__undo">
        <UndoButton :host="host" :items="items" :label="t('change.undoTurn')" @problem="problem = $event" />
      </span>
    </div>
    <p v-if="problem" class="kt-turn-changes__note text-[color:var(--kg-ink-amber)]" role="status" data-test="turn-changes-problem">{{ problem }}</p>
    <div v-if="open" data-test="turn-changes-list">
      <div v-for="(file, at) in shown" :key="file.path" class="kt-v2-line kt-turn-changes__row border-t">
        <component :is="press ? 'button' : 'div'" :type="press ? 'button' : undefined" class="kt-turn-changes__file" :title="signsShown(file.path)" :data-test="`turn-file-${at}`" @click="press?.(at)">
          <span class="flex-1 min-w-0">
            <span class="block truncate kt-text-body">{{ signsShown(baseName(file.path)) }}</span>
            <PathText v-if="folderOf(file.path)" class="font-mono kt-text-caption text-warm-600 dark:text-warm-400" :path="folderOf(file.path)" :title="file.path" />
          </span>
          <ChangeCounts :counts="file.counts" />
          <span v-if="press" class="i-carbon-chevron-right shrink-0 text-warm-400" aria-hidden="true" />
        </component>
        <UndoButton v-if="files.length > 1 && file.items.length" :host="host" :items="file.items" @problem="problem = $event" />
      </div>
      <button v-if="files.length > shown.length" type="button" class="kt-v2-line kt-turn-changes__all border-t" data-test="turn-changes-all" @click="all = true">{{ t("touch.files.showAll", { n: files.length }) }}</button>
    </div>
    <CommandsStay v-if="changed && (open || problem)" :commands="turn.commands" class="kt-v2-line kt-turn-changes__note border-t" />
  </section>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed, ref } from "vue"

import PathText from "@/design/PathText.vue"
import { useFileLinks } from "@/features/markdown/fileLinks"
import ChangeCounts from "@/features/chat/tools/change/ChangeCounts.vue"
import UndoButton from "@/features/chat/tools/change/UndoButton.vue"
import { useChangeHost } from "@/features/chat/tools/change/changeHost"
import { placesOf } from "@/features/chat/tools/change/changeHunks"
import { useUndoing } from "@/features/chat/tools/change/useUndoing"
import CommandsStay from "@/features/chat/changes/CommandsStay.vue"
import { turnFiles } from "@/features/chat/changes/turnFiles"
import { useTurnChanges } from "@/features/chat/changes/useTurnChanges"
import { pathBelow } from "@/features/files/paths"
import { baseName } from "@/features/files/languageOf"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * What the turn that ends at message `index` changed in files, to look at and to take back
 * where the page can: one line that opens to the list of them. A press shows the change of a
 * file, with `show(list, at)` where the page has a page for that, else in the file.
 */
const props = defineProps({
  messages: { type: Array, required: true },
  index: { type: Number, required: true },
  creature: { type: String, required: true },
  show: { type: Function, default: null },
})

const FEW = 4

const { t } = useI18n()
const host = useChangeHost()
const openFile = useFileLinks()
const open = ref(false)
const all = ref(false)
const problem = ref("")
const { turn, items, counts, pwd } = useTurnChanges(props, host)
const { possible, undone } = useUndoing(
  host,
  () => items.value,
  () => {},
)
// A file may be written again just as it was.
const changed = computed(() => counts.value.added + counts.value.removed > 0 || items.value.some(({ change }) => placesOf(change).length))
const files = computed(() => turnFiles(props.messages, props.index, turn.value.files, pwd.value))
const shown = computed(() => (all.value || files.value.length <= FEW ? files.value : files.value.slice(0, FEW - 1)))
const folderOf = (path) => pathBelow(pwd.value, path).split("/").slice(0, -1).join("/")

const press = computed(() => {
  if (props.show)
    return (at) =>
      props.show(
        files.value.map(({ path }) => ({ path, creature: props.creature })),
        at,
      )
  if (!openFile) return null
  return (at) => {
    const { path, items } = files.value[at]
    openFile({ path, line: items[0]?.change.hunks?.[0]?.at || null, endLine: null })
  }
})
</script>

<style scoped>
.kt-turn-changes {
  align-self: flex-start;
  min-width: min(22rem, 100%);
  max-width: 100%;
  margin-block: 0.5rem 0.25rem;
  border-width: 1px;
  border-style: solid;
  border-radius: 0.5rem;
  font-size: var(--kt-fs-caption);
  overflow: hidden;
}
.kt-turn-changes__row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-height: 2.25rem;
  padding-inline: 0.875rem 0.375rem;
}
/* Undo goes below what changed where both have no room. */
.kt-turn-changes__row:has(> .kt-turn-changes__head) {
  gap: 0 1rem;
  flex-wrap: wrap;
}
/* Words that end a row stand above those of Undo, whose button reaches further. */
.kt-turn-changes__row:has(> .kt-turn-changes__undo) {
  padding-inline-end: 0.875rem;
}
/* One row high: without room for its words they wrap below it, out of sight. The list says the same. */
.kt-turn-changes__stays {
  display: flex;
  flex: 1 1 0;
  flex-wrap: wrap;
  align-content: flex-start;
  justify-content: flex-end;
  column-gap: 1rem;
  min-width: 0;
  height: 1.5em;
  margin-inline-start: -1rem;
  line-height: 1.5;
  overflow: hidden;
  cursor: pointer;
}
.kt-turn-changes__stays::before {
  width: 0;
  height: 100%;
  content: "";
}
.kt-turn-changes__undo {
  display: flex;
  align-items: center;
  min-height: 2.25rem;
  margin-inline: auto -0.5rem;
}
.kt-turn-changes__head,
.kt-turn-changes__file,
.kt-turn-changes__all {
  padding: 0;
  border-width: 0;
  background: none;
  color: var(--kg-text);
  text-align: start;
}
.kt-turn-changes__head,
.kt-turn-changes__file {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
}
.kt-turn-changes__head {
  flex: 1 1 auto;
  min-height: 2.25rem;
}
.kt-turn-changes__head:has(+ .kt-turn-changes__stays) {
  flex-grow: 0;
}
@media (pointer: coarse) {
  .kt-turn-changes__head,
  .kt-turn-changes__file {
    min-height: 2.75rem;
  }
}
.kt-turn-changes__file {
  min-height: 2.25rem;
  padding-block: 0.25rem;
}
/* No button for undoing stands at the end of the row. */
.kt-turn-changes__row > :is(.kt-turn-changes__head, .kt-turn-changes__file):last-child {
  padding-inline-end: 0.5rem;
}
button.kt-turn-changes__head,
button.kt-turn-changes__file,
.kt-turn-changes__all {
  cursor: pointer;
}
.kt-turn-changes__all {
  width: 100%;
  min-height: 2.25rem;
  padding-inline: 0.875rem;
  border-top-width: 1px;
  border-top-style: solid;
  color: var(--kg-ink-iolite);
}
button.kt-turn-changes__file:hover {
  color: var(--kg-ink-iolite);
}
.kt-turn-changes__note {
  margin: 0;
  padding: 0.375rem 0.875rem 0.5rem;
  line-height: 1.4;
}
@media (pointer: coarse) {
  .kt-turn-changes__head,
  .kt-turn-changes__all {
    min-height: 2.75rem;
  }
  .kt-turn-changes__file {
    min-height: 3.25rem;
  }
}
</style>
