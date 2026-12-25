<template>
  <button v-bind="$attrs" type="button" class="flex items-center gap-1.5 min-w-0 min-h-7 rounded-md hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="text" aria-haspopup="menu" :aria-expanded="!!anchor" data-test="guest-presence" @click="anchor = buttonMenuAnchor($event, { align: 'start' })">
    <GuestMark /><span class="truncate">{{ text }}</span
    ><span class="i-carbon-chevron-down shrink-0" />
  </button>
  <Teleport v-if="anchor" to="body">
    <div ref="backdropEl" class="fixed inset-0 z-[3000]" @pointerdown.self="anchor = null" @contextmenu.prevent.self="anchor = null">
      <div ref="menuEl" class="kt-tap absolute w-72 max-w-[calc(100vw-16px)] rounded-lg border border-solid border-warm-200 dark:border-warm-700 bg-white dark:bg-warm-900 shadow-xl p-1.5" :aria-label="text" role="menu" data-test="guest-menu">
        <p class="m-0 px-2 pt-1 pb-1.5 kt-text-caption text-warm-500">{{ t("guests.elsewhere") }}</p>
        <button v-if="row?.here" type="button" role="menuitem" class="w-full min-h-8 max-sm:min-h-11 px-2 rounded-md flex items-center gap-2 text-left kt-text-body text-warm-700 dark:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-800" data-test="guest-stop" @click="choose('stop')"><span class="i-carbon-stop shrink-0" />{{ t("guests.stop") }}</button>
        <button type="button" role="menuitem" class="w-full min-h-8 max-sm:min-h-11 px-2 rounded-md flex items-center gap-2 text-left kt-text-body text-coral-shadow dark:text-coral-light hover:bg-coral/10" data-test="guest-leave" @click="choose('leave')"><span class="i-carbon-exit shrink-0" />{{ t("guests.remove") }}</button>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, ref } from "vue"

import GuestMark from "@/design/marks/GuestMark.vue"
import { buttonMenuAnchor, useFloatingMenu } from "@/design/menu/useFloatingMenu"
import { presenceText } from "@/features/symbionts/model/presence"
import { useI18n } from "@/platform/i18n/i18n"

/** Whether an outside agent (`row` of `useGuest`) hears a message now. A click offers to ask it to `stop` or to `leave`. */
defineOptions({ inheritAttrs: false })
const props = defineProps({ row: { type: Object, default: null } })
const emit = defineEmits(["stop", "leave"])

const { t, locale } = useI18n()
const anchor = ref(null)
const backdropEl = ref(null)
const menuEl = ref(null)
useFloatingMenu({ backdropEl, menuEl, anchor: () => anchor.value, onClose: () => (anchor.value = null) })

function choose(what) {
  anchor.value = null
  emit(what)
}

const text = computed(() => [t("guests.mark"), props.row && presenceText(props.row, t, locale.value)].filter(Boolean).join(" · "))
</script>
