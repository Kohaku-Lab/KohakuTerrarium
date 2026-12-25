<template>
  <section v-if="turn.files.length" class="kt-v2-line kt-turn-changes" data-test="turn-changes">
    <div class="kt-turn-changes__row">
      <button type="button" class="kt-turn-changes__head" :aria-expanded="open" data-test="turn-changes-toggle" @click="open = !open">
        <span class="i-carbon-document-multiple-01 shrink-0" aria-hidden="true" />
        <span class="truncate">{{ t("change.files", { n: turn.files.length }) }}</span>
        <span v-if="undone" class="shrink-0 text-warm-500" data-test="turn-changes-undone">{{ t("change.undone") }}</span>
        <ChangeCounts v-else :counts="counts" />
        <span class="i-carbon-chevron-down shrink-0 kt-text-micro transition-transform" :class="open ? 'rotate-180' : ''" aria-hidden="true" />
      </button>
      <UndoButton :host="host" :items="items" :label="t('change.undoTurn')" @problem="problem = $event" />
    </div>
    <p v-if="problem" class="kt-turn-changes__note text-[color:var(--kg-ink-amber)]" role="status" data-test="turn-changes-problem">{{ problem }}</p>
    <div v-if="open" class="kt-v2-line border-t py-1" data-test="turn-changes-list">
      <div v-for="file in turn.files" :key="file.path" class="kt-turn-changes__row">
        <component :is="openFile ? 'button' : 'div'" :type="openFile ? 'button' : undefined" class="kt-turn-changes__file" :class="{ 'is-only-named': !openFile }" :title="file.path" @click="openFile?.({ path: file.path, line: file.items[0].change.hunks?.[0]?.at || null, endLine: null })">
          <PathText :path="pathBelow(pwd, file.path)" :title="file.path" />
          <ChangeCounts :counts="file.counts" />
        </component>
        <UndoButton :host="host" :items="file.items" @problem="problem = $event" />
      </div>
    </div>
    <CommandsStay v-if="open || problem" :commands="turn.commands" class="kt-turn-changes__note" />
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import PathText from "@/design/PathText.vue"
import { useFileLinks } from "@/features/chat/markdown/fileLinks"
import ChangeCounts from "@/features/chat/tools/change/ChangeCounts.vue"
import UndoButton from "@/features/chat/tools/change/UndoButton.vue"
import { useChangeHost } from "@/features/chat/tools/change/changeHost"
import { useUndoing } from "@/features/chat/tools/change/useUndoing"
import CommandsStay from "@/features/session/chat/CommandsStay.vue"
import { useTurnChanges } from "@/features/session/model/changes/useTurnChanges"
import { pathBelow } from "@/features/session/model/files/paths"
import { useI18n } from "@/platform/i18n/i18n"

/** What the turn that ends at message `index` changed in files, to look at and to take back where the page can. */
const props = defineProps({
  messages: { type: Array, required: true },
  index: { type: Number, required: true },
  creature: { type: String, required: true },
})

const { t } = useI18n()
const host = useChangeHost()
const openFile = useFileLinks()
const open = ref(false)
const problem = ref("")
const { turn, items, counts, pwd } = useTurnChanges(props, host)
const { undone } = useUndoing(
  host,
  () => items.value,
  () => {},
)
</script>

<style scoped>
.kt-turn-changes {
  align-self: flex-start;
  max-width: 100%;
  min-width: min(22rem, 100%);
  margin-block: 0.25rem 0.5rem;
  border-width: 1px;
  border-style: solid;
  border-radius: 0.5rem;
  font-size: var(--kt-fs-caption);
}
.kt-turn-changes__row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-height: 2rem;
  padding-inline: 0.75rem 0.25rem;
}
/* Undo goes below what changed where both have no room. */
.kt-turn-changes__row:has(> .kt-turn-changes__head) {
  flex-wrap: wrap;
}
.kt-turn-changes__head,
.kt-turn-changes__file {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
  padding: 0;
  border: 0;
  background: none;
  color: var(--kg-text);
  text-align: start;
  cursor: pointer;
}
.kt-turn-changes__head {
  flex: 1 1 auto;
  min-height: 2rem;
}
@media (pointer: coarse) {
  .kt-turn-changes__head,
  .kt-turn-changes__file {
    min-height: 2.75rem;
  }
}
.kt-turn-changes__file {
  font-family: var(--font-mono, ui-monospace, "Cascadia Mono", Consolas, monospace);
}
.kt-turn-changes__file.is-only-named {
  cursor: default;
}
.kt-turn-changes__file:not(.is-only-named):hover {
  color: var(--kg-ink-iolite);
}
.kt-turn-changes__note {
  margin: 0;
  padding: 0 0.75rem 0.5rem;
  line-height: 1.125rem;
}
</style>
