<template>
  <div :id="listId" class="kt-mentions kt-v2-float kt-v2-edge" role="listbox" :aria-label="t('reference.pick')" data-test="mentions" @mousedown.prevent>
    <button v-for="(option, i) in options" :id="`${listId}-${i}`" :key="option.key" :ref="(el) => (rows[i] = el)" type="button" role="option" class="kt-mentions__row" :class="{ 'is-on': i === selected }" :aria-selected="i === selected" :data-test="option.kind === 'member' ? `room-name-${option.member.name}` : `mention-file-${option.file.shown}`" :title="option.file?.shown" @mousemove="$emit('select', i)" @click="$emit('choose', option)">
      <template v-if="option.kind === 'member'">
        <span v-if="option.member.everybody" class="i-carbon-events shrink-0 w-6 text-warm-500" /><RoomFace v-else :name="option.member.name" class="!w-6 !h-6" /><span class="flex-1 min-w-0 truncate">{{ option.member.name }}</span
        ><span class="shrink-0 kt-text-caption text-warm-500">{{ option.member.everybody ? t("attention.everybody") : v2t(`room.mode.${option.member.outside ? "outside" : modeOf(option.member)}`) }}</span>
      </template>
      <template v-else>
        <span class="i-carbon-document shrink-0 w-6 text-warm-500" /><span class="min-w-0 truncate" :class="option.file.folder ? 'max-w-[70%] shrink-0' : 'flex-1'"
          ><template v-for="(part, n) in parts(signsShown(option.file.name))" :key="n"
            ><mark v-if="part.hit" class="kt-mentions__hit">{{ part.text }}</mark
            ><template v-else>{{ part.text }}</template></template
          ></span
        ><span v-if="option.file.folder" class="flex-1 min-w-0 truncate text-left kt-text-caption text-warm-500" dir="rtl"
          ><bdi>{{ signsShown(option.file.folder) }}</bdi></span
        ><span v-if="option.file.changed" class="shrink-0 rounded-full px-2 py-0.5 kt-text-caption kt-mentions__changed">{{ t("reference.justChanged") }}</span>
      </template>
    </button>
    <p v-if="!word" class="m-0 px-2.5 py-1.5 kt-text-caption text-warm-500" data-test="mentions-hint">{{ t("reference.typeName") }}</p>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { nextTick, watch } from "vue"

import RoomFace from "@/features/chat/room/RoomFace.vue"
import { modeOf } from "@/features/chat/room/useRoomMembers"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useI18n } from "@/platform/i18n/i18n"

/** The members and files to pick from after an `@`. It never takes the focus from the text field. */
const props = defineProps({
  options: { type: Array, required: true },
  word: { type: String, default: "" },
  selected: { type: Number, default: 0 },
  listId: { type: String, default: "kt-mentions" },
})
defineEmits(["choose", "select"])

const { t } = useI18n()
const v2t = useV2T()
const rows = []
watch(
  () => props.selected,
  (i) => nextTick(() => rows[i]?.scrollIntoView?.({ block: "nearest" })),
)

/** `name` cut around the typed word. */
function parts(name) {
  const at = props.word ? name.toLowerCase().indexOf(props.word) : -1
  if (at < 0) return [{ text: name }]
  const end = at + props.word.length
  return [{ text: name.slice(0, at) }, { text: name.slice(at, end), hit: true }, { text: name.slice(end) }].filter((part) => part.text)
}
</script>

<style scoped>
.kt-mentions {
  position: absolute;
  z-index: 40;
  inset-inline: 0;
  bottom: calc(100% + 0.25rem);
  max-height: min(16.5rem, 45vh);
  overflow-y: auto;
  padding: 0.3125rem;
  border-width: 1px;
  border-radius: 0.75rem;
  box-shadow: 0 8px 24px rgb(0 0 0 / 0.16);
}
.kt-mentions__row {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  width: 100%;
  min-height: 2.25rem;
  padding: 0 0.625rem;
  border: 0;
  border-radius: 0.375rem;
  background: none;
  color: var(--kg-text);
  font: inherit;
  font-size: var(--kt-fs-body);
  text-align: left;
  cursor: pointer;
}
.kt-mentions__row.is-on {
  background: var(--kg-wash-iolite);
}
.kt-mentions__hit {
  background: none;
  color: var(--kg-ink-iolite);
  font-weight: 600;
}
.kt-mentions__changed {
  background: var(--kg-wash-iolite);
  color: var(--kg-ink-iolite);
}
@media (pointer: coarse) {
  .kt-mentions__row {
    min-height: 2.75rem;
  }
}
</style>
