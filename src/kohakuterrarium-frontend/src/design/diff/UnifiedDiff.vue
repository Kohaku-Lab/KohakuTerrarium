<template>
  <div class="kt-diff" :class="wrap ? '' : 'kt-diff--long'" :style="{ '--digits': digits }" data-test="unified-diff">
    <section v-for="(hunk, h) in hunks" :key="keyOf(hunk, h)">
      <button v-if="gapBefore(hunks, h) && expandable" type="button" class="kt-diff__side w-full min-h-11 flex items-center justify-center gap-2 px-3 kt-text-body text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`diff-gap-${h}`" @click="$emit('expand', h)"><span class="i-carbon-arrows-vertical shrink-0" />{{ t("touch.files.gap", { n: gapBefore(hunks, h) }) }}</button>
      <header class="kt-diff__head kt-v2-line kt-v2-chrome kt-diff__side flex items-center gap-2 pl-3 border-y">
        <span class="flex-1 min-w-0 truncate font-mono kt-text-body text-warm-600 dark:text-warm-400">{{ headOf(hunk) }}</span>
        <button v-if="askable" type="button" class="h-11 shrink-0 px-3 flex items-center gap-1.5 kt-text-body font-medium text-iolite dark:text-iolite-light active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="t('touch.files.askPart')" :data-test="`diff-ask-${h}`" @click="$emit('pick', changedPart(hunks, h))"><span class="i-carbon-chat kt-text-emphasis" />{{ t("touch.files.ask") }}</button>
        <slot name="actions" :index="h" />
      </header>
      <div @click="onLine($event, h)">
        <div v-for="block in blocksOf(hunk)" :key="block.from" class="kt-diff__block" :style="{ containIntrinsicBlockSize: `auto ${block.lines.length * 22}px` }">
          <div v-for="(line, i) in block.lines" :key="i" class="kt-diff__line" :class="[`kt-diff__line--${line.kind}`, isPicked(h, block.from + i) ? 'kt-diff__line--picked' : '']" :data-i="block.from + i" :data-new="line.new">
            <span class="kt-diff__n">{{ lineNumber(line) }}</span
            ><span class="kt-diff__sign" :aria-label="line.kind === 'context' ? undefined : t(`touch.files.${line.kind}`)">{{ SIGNS[line.kind] }}</span
            ><span class="kt-diff__text">{{ line.text }}<i v-if="line.cut" class="text-warm-500"> …</i></span>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { SIGNS, changedPart, gapBefore, lineNumber } from "@/design/diff/diffLines"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * A change of one file, read-only: hunks with one column of line numbers. Long
 * lines wrap under their own start, or with `wrap` off the block is as wide as
 * the longest (its scroller is then an inline-size container). `pick` gives the tapped line or what a hunk changes as
 * `{ hunk, from, to }`; `expand` asks for the lines left out before a hunk.
 * The slot `actions` lies in the head of hunk number `index`.
 */
const props = defineProps({
  hunks: { type: Array, required: true },
  wrap: { type: Boolean, default: true },
  picked: { type: Object, default: null },
  askable: { type: Boolean, default: false },
  expandable: { type: Boolean, default: false },
})
const emit = defineEmits(["pick", "expand"])

// Blocks out of view are neither laid out nor painted.
const BLOCK = 80

const { t } = useI18n()

const digits = computed(() => (props.hunks.every((hunk) => hunk.new_start == null) ? 0 : Math.max(2, ...props.hunks.map((hunk) => String((hunk.new_start || 0) + (hunk.new_lines || 0)).length))))
const keyOf = (hunk, h) => (hunk.new_start == null ? `call:${h}` : `${hunk.old_start}:${hunk.new_start}`)
const isPicked = (h, i) => props.picked?.hunk === h && i >= props.picked.from && i <= props.picked.to

const blocks = new WeakMap()
function blocksOf(hunk) {
  if (!blocks.has(hunk))
    blocks.set(
      hunk,
      Array.from({ length: Math.ceil(hunk.lines.length / BLOCK) }, (_, b) => ({ from: b * BLOCK, lines: hunk.lines.slice(b * BLOCK, (b + 1) * BLOCK) })),
    )
  return blocks.get(hunk)
}

function headOf(hunk) {
  if (hunk.new_start == null) return hunk.header
  const last = hunk.new_start + Math.max(0, hunk.new_lines - 1)
  const place = last > hunk.new_start ? t("touch.files.lines", { from: hunk.new_start, to: last }) : t("touch.files.line", { n: hunk.new_start })
  return [place, hunk.header].filter(Boolean).join("  ")
}

function onLine(event, h) {
  const row = event.target.closest("[data-i]")
  if (!row || !props.askable || String(globalThis.getSelection?.() || "")) return
  emit("pick", { hunk: h, from: Number(row.dataset.i), to: Number(row.dataset.i) })
}
</script>

<style scoped>
.kt-diff {
  min-width: 100%;
  font: 12.5px/20px var(--font-mono, ui-monospace, "Cascadia Mono", Consolas, monospace);
}
.kt-diff--long {
  width: max-content;
}
.kt-diff__head {
  position: sticky;
  top: 0;
  z-index: 1;
}
/* What is not code stays in view while long lines scroll sideways. */
.kt-diff--long .kt-diff__side {
  left: 0;
  width: 100cqi;
}
.kt-diff--long button.kt-diff__side {
  position: sticky;
}
.kt-diff__block {
  content-visibility: auto;
}
.kt-diff__line {
  scroll-margin-block: 48px;
  display: flex;
  min-height: 22px;
  color: var(--kt-color-warm-800);
}
.dark .kt-diff__line {
  color: var(--kt-color-warm-100);
}
.kt-diff__n {
  flex: none;
  width: calc(var(--digits) * 1ch + 14px);
  padding: 1px 6px 1px 0;
  text-align: right;
  font-size: var(--kt-fs-caption);
  color: var(--kt-color-warm-600);
  user-select: none;
}
.dark .kt-diff__n {
  color: var(--kt-color-warm-400);
}
.kt-diff__sign {
  flex: none;
  width: 14px;
  padding: 1px 0;
  text-align: center;
  user-select: none;
}
.kt-diff__text {
  flex: 1;
  min-width: 0;
  padding: 1px 10px 1px calc(2px + 2ch);
  text-indent: -2ch;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  tab-size: 4;
}
.kt-diff--long .kt-diff__text {
  white-space: pre;
}
.kt-diff__line--added {
  background: rgb(90 158 111 / 0.17);
}
.kt-diff__line--added .kt-diff__sign {
  color: var(--kt-color-sage-shadow);
}
.kt-diff__line--removed {
  background: rgb(212 107 107 / 0.17);
}
.kt-diff__line--removed .kt-diff__sign {
  color: var(--kt-color-coral-shadow);
}
.dark .kt-diff__line--added .kt-diff__sign {
  color: var(--kt-color-sage-light);
}
.dark .kt-diff__line--removed .kt-diff__sign {
  color: var(--kt-color-coral-light);
}
.kt-diff__line--picked {
  background: rgb(90 79 207 / 0.2);
  box-shadow: inset 3px 0 0 var(--kg-mark-iolite);
}
</style>
