<template>
  <div ref="menuEl" role="menu" :aria-label="t('newTab.menu')" class="absolute top-9 [@media(pointer:coarse)]:top-12 right-2 z-30 w-56 bg-warm-50 dark:bg-warm-900 border border-solid border-warm-200 dark:border-warm-700 rounded shadow-lg py-1 kt-text-body">
    <button role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" :disabled="!canReopen" @click="reopen">
      <span class="i-carbon-undo" />
      {{ t("newTab.reopen") }}
      <span v-if="!canReopen" class="ml-auto text-warm-400">{{ t("newTab.empty") }}</span>
    </button>
    <button role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" @click="goDashboard">
      <span class="i-carbon-home" />
      {{ t("newTab.dashboard") }}
    </button>
    <div class="border-t border-warm-200 dark:border-warm-700 my-1" />
    <button role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" @click="openCatalog">
      <span class="i-carbon-catalog" />
      {{ t("newTab.library") }}
    </button>
    <button role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" @click="openSettings">
      <span class="i-carbon-settings" />
      {{ t("newTab.settings") }}
    </button>
    <button v-if="auth.isAdmin" role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" @click="openAdmin">
      <span class="i-carbon-user-admin" />
      {{ t("newTab.admin") }}
    </button>
    <template v-if="extensionTabs.length">
      <div class="border-t border-warm-200 dark:border-warm-700 my-1" />
      <button v-for="ext in extensionTabs" :key="ext.key" role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" :data-ext-tab="ext.key" :title="ext.package" @click="openExtension(ext.key)">
        <span :class="ext.icon" />
        <span class="truncate">{{ ext.label }}</span>
      </button>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { useLayer } from "@/design/layer/useLayer"
import { extensionTabLaunchers, openExtensionTab } from "@/ext/host/registry"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const tabs = useTabsStore()
const auth = useAuthStore()
const props = defineProps({
  // New tabs open into this group when set (the strip's own group).
  groupId: { type: String, default: null },
})
const emit = defineEmits(["close"])

const menuEl = ref(null)
useLayer(menuEl, { close: () => emit("close"), menu: true })

/** A press beside it closes it; the button that opened it does that itself. */
function onPress({ target }) {
  if (!menuEl.value?.contains(target) && !target.closest?.("[data-test='new-tab']")) emit("close")
}
onMounted(() => document.addEventListener("pointerdown", onPress, true))
onBeforeUnmount(() => document.removeEventListener("pointerdown", onPress, true))

const canReopen = computed(() => tabs.recentlyClosed.length > 0)

function focusGroup() {
  if (props.groupId) tabs.setFocusedGroup(props.groupId)
}

function reopen() {
  focusGroup()
  tabs.reopenLastClosed()
  emit("close")
}
function goDashboard() {
  focusGroup()
  tabs.openTab({ kind: "dashboard", id: "dashboard" })
  emit("close")
}
function openCatalog() {
  focusGroup()
  tabs.openTab({ kind: "catalog", id: "catalog" })
  emit("close")
}
function openSettings() {
  focusGroup()
  tabs.openTab({ kind: "settings", id: "settings" })
  emit("close")
}
const extensionTabs = computed(() => extensionTabLaunchers())

function openExtension(key) {
  focusGroup()
  openExtensionTab(key)
  emit("close")
}
function openAdmin() {
  focusGroup()
  tabs.openTab({ kind: "admin", id: "admin" })
  emit("close")
}
</script>
