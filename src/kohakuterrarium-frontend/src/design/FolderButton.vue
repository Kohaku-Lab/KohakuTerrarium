<template>
  <button v-bind="$attrs" ref="buttonEl" type="button" class="kt-folder-button" :class="{ 'is-asking': asks }" :title="title" :aria-label="[title, ...says].join(', ')" aria-haspopup="dialog" :aria-expanded="open" :disabled="disabled" :data-test="testId" @mousedown="keepsKeyboard" @click="toggle"><slot :open="open" /></button>
  <Teleport to="body">
    <Transition name="kt-folder">
      <div v-if="open" ref="folderEl" class="kt-v2 kt-folder fixed inset-0 z-[2000]" role="dialog" aria-modal="true" :aria-label="title" :data-test="`${testId}-open`" @click.capture="onClick">
        <div class="kt-folder__beside absolute inset-0 bg-black/45" data-test="folder-beside" @mousedown="keepsKeyboard" @click="close" />
        <section ref="panelEl" class="kt-folder__panel kt-tap kt-v2-float kt-v2-edge absolute border rounded-2xl shadow-2xl overflow-y-auto overscroll-contain" :style="place">
          <template v-for="group in groups.filter((one) => one.items.length)" :key="group.id">
            <h3 v-if="group.title" class="m-0 px-1.5 pt-1 pb-1.5 kt-text-caption font-semibold text-warm-600 dark:text-warm-400">{{ group.title }}</h3>
            <div class="kt-folder__fields" :data-test="`folder-${group.id}`">
              <button v-for="item in group.items" :key="item.id" type="button" class="kt-folder__field kt-v2-canvas kt-v2-line border rounded-xl active:bg-warm-200/60 dark:active:bg-warm-800" :class="{ 'is-asking': item.asks, 'is-on': item.on }" :aria-label="item.heardAs" :aria-current="item.on ? 'true' : undefined" :disabled="item.disabled" :data-test="item.id" v-bind="item.marks" @mousedown="keepsKeyboard" @click="press(item)">
                <span class="kt-folder__sign"><component :is="item.sign" v-if="item.sign" v-bind="item.signProps" /><span v-else :class="[item.icon, item.asks ? '' : 'text-warm-500']" /></span>
                <span class="kt-folder__name text-warm-800 dark:text-warm-100">{{ item.name }}</span>
                <span v-if="item.value" class="kt-folder__value text-warm-600 dark:text-warm-400" :class="{ 'font-mono': item.figures }">{{ item.value }}</span>
              </button>
            </div>
          </template>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from "vue"

import { useLayer } from "@/design/dom/useLayer"
import { ownRect, ownScreen } from "@/platform/device/pageZoom"
import { isTextField } from "@/platform/keyboard/focus/stops"
import { useBackClose } from "@/platform/navigation/useBackClose"
import { useOpeningTap } from "@/platform/navigation/useOpeningTap"

/**
 * A folder as on the home screen of a phone: a button that shows in little what is in it (its slot),
 * and that grows in its place into a grid of large fields. `groups` are `{ id, title, items }`, an
 * item is `{ id, name, value, icon, run }`; `sign` with `signProps` is a drawing instead of the icon,
 * `marks` are attributes of its field, `on` marks the one that is open, `asks` one that needs the user. `says` are the words for what the
 * closed folder shows, `asks` marks it. A field, a press beside it, Back and Esc close it; a keyboard on the
 * screen stays as it is.
 */
defineOptions({ inheritAttrs: false })
defineProps({
  title: { type: String, required: true },
  says: { type: Array, default: () => [] },
  groups: { type: Array, required: true },
  asks: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  testId: { type: String, default: "folder" },
})
const open = defineModel("open", { type: Boolean, default: false })

/** What stays free beside the folder, and between it and its button. */
const MARGIN = 8
const WIDEST = 384

const buttonEl = ref(null)
const folderEl = ref(null)
const panelEl = ref(null)
const place = ref({})
let openingTap = () => {}
const onClick = (event) => openingTap(event)
const close = () => (open.value = false)

/** A press leaves the focus in the field that has it. */
const keepsKeyboard = (event) => isTextField(document.activeElement) && event.preventDefault()

function toggle() {
  if (!open.value) openingTap = useOpeningTap()
  open.value = !open.value
}

function press(item) {
  close()
  item.run()
}

/** Over the button, from the side of the screen it is nearer to. */
function stand() {
  if (!folderEl.value || !buttonEl.value) return
  const button = ownRect(buttonEl.value.getBoundingClientRect())
  const { bottom } = ownRect(folderEl.value.getBoundingClientRect())
  const screen = ownScreen()
  const width = Math.min(screen.width - 2 * MARGIN, WIDEST)
  const middle = (button.left + button.right) / 2
  const left = middle < screen.width / 2 ? MARGIN : screen.width - MARGIN - width
  place.value = {
    left: `${left}px`,
    width: `${width}px`,
    bottom: `${Math.max(MARGIN, bottom - button.top + MARGIN / 2)}px`,
    maxHeight: `${Math.max(120, button.top - 2 * MARGIN)}px`,
    transformOrigin: `${middle - left}px 100%`,
  }
}

let sizes = null
watch(open, async (now) => {
  sizes?.disconnect()
  if (!now) return
  await nextTick()
  stand()
  if (typeof ResizeObserver === "undefined" || !folderEl.value) return
  sizes = new ResizeObserver(stand)
  sizes.observe(folderEl.value)
})
onBeforeUnmount(() => sizes?.disconnect())
useBackClose(close, open)
useLayer(folderEl, { close })
</script>

<style scoped>
.kt-folder {
  bottom: var(--kt-keyboard, 0px);
}
.kt-folder__panel {
  padding: 0.625rem;
}
.kt-folder__fields {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(5.5rem, 50% - 0.25rem), 1fr));
  gap: 0.5rem;
}
.kt-folder__fields + h3 {
  margin-top: 0.625rem;
}
.kt-folder__field {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1px;
  min-width: 0;
  min-height: 4.75rem;
  padding: 0.5rem 0.125rem;
  color: inherit;
  text-align: center;
}
.kt-folder__field:disabled {
  opacity: 0.5;
}
.kt-folder__field.is-on {
  background: var(--kg-wash-iolite);
  border-color: var(--kg-edge-iolite);
}
.kt-folder__field.is-asking {
  background: var(--kg-wash-amber);
  border-color: color-mix(in srgb, var(--kt-color-amber, #d4920a) 50%, transparent);
}
.kt-folder__sign {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 1.875rem;
  font-size: 1.25rem;
}
.kt-folder__name,
.kt-folder__value {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
}
.kt-folder__name {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  font-size: var(--kt-fs-caption);
  line-height: 1.3;
  overflow-wrap: anywhere;
}
.kt-folder__value {
  font-size: var(--kt-fs-micro);
  line-height: 1.3;
  white-space: nowrap;
}
.kt-folder-enter-active,
.kt-folder-leave-active {
  transition: opacity 0.16s ease;
}
.kt-folder-enter-active .kt-folder__panel {
  transition: transform 0.2s cubic-bezier(0.2, 0.9, 0.3, 1.1);
}
.kt-folder-leave-active .kt-folder__panel {
  transition: transform 0.16s ease-in;
}
.kt-folder-enter-from,
.kt-folder-leave-to {
  opacity: 0;
}
.kt-folder-enter-from .kt-folder__panel,
.kt-folder-leave-to .kt-folder__panel {
  transform: scale(0.12);
}
@media (prefers-reduced-motion: reduce) {
  .kt-folder-enter-active,
  .kt-folder-leave-active,
  .kt-folder-enter-active .kt-folder__panel,
  .kt-folder-leave-active .kt-folder__panel {
    transition: none;
  }
}
</style>
