<template>
  <ShortcutWindow v-if="used" v-model="open" />
</template>

<script setup>
import { onMounted, onUnmounted, ref } from "vue"

import { useOnce } from "@/design/dom/useOnce"
import { lazyView } from "@/platform/pageVersion/lazyView"

/** Opens the list of the keys with "?"; its code loads after the first screen. */
const ShortcutWindow = lazyView(() => import("@/features/shell/commands/ShortcutWindow.vue"), { quiet: true })

const open = ref(false)
const used = useOnce(open)

function _isEditable(el) {
  if (!el) return false
  if (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT") return true
  return el.isContentEditable
}

function onKeyDown(e) {
  if (e.key !== "?" || e.ctrlKey || e.metaKey || e.altKey) return
  if (_isEditable(e.target)) return
  e.preventDefault()
  open.value = true
}

onMounted(() => window.addEventListener("keydown", onKeyDown))
onUnmounted(() => window.removeEventListener("keydown", onKeyDown))
</script>
