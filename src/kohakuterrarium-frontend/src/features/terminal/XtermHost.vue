<template>
  <div ref="areaEl" class="h-full min-h-0 flex flex-col pl-2 pt-1 bg-[var(--kg-code)]">
    <div ref="termEl" class="flex-1 min-h-0 min-w-0" role="button" tabindex="0" :aria-label="`${t('keys.terminal')}. ${t('keys.takes')}`" data-region-start data-test="terminal" @keydown.self="onFrameKey" />
    <p v-if="told" class="shrink-0 m-0 py-1 kt-text-caption text-warm-600 dark:text-warm-300" role="status" data-test="terminal-told">{{ t("keys.hasThem") }}</p>
    <div v-if="byFinger" class="shrink-0 flex gap-1 py-1 pr-2 overflow-x-auto scrollbar-none" data-test="terminal-keys">
      <button v-for="key in KEYS" :key="key.name" type="button" class="shrink-0 h-11 min-w-11 px-3 rounded-lg border kt-v2-line kt-text-body font-mono text-warm-700 dark:text-warm-200 active:bg-warm-200/60 dark:active:bg-warm-800" @pointerdown.prevent @click="press(key)">{{ key.name }}</button>
    </div>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref, watch } from "vue"
import { Terminal } from "@xterm/xterm"
import { FitAddon } from "@xterm/addon-fit"
import { Unicode11Addon } from "@xterm/addon-unicode11"
import { WebLinksAddon } from "@xterm/addon-web-links"
import "@xterm/xterm/css/xterm.css"

import { useThemeStore } from "@/platform/prefs/theme"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"
import { useTakesKeys } from "@/platform/keyboard/keys/useTakesKeys"
import { terminalTheme } from "@/features/terminal/terminalTheme"
import { useDensity } from "@/platform/device/useDensity"
import { openExternal } from "@/platform/links/openLinks"
import { openSocket } from "@/platform/ws/wsUrl"

/**
 * An xterm bound to the pty WebSocket `path`, a /ws/... path.
 * Speaks the backend pty protocol: {type: input|resize} out,
 * {type: output|error|ended} in. Reconnects when `path` changes. For a finger the keys that
 * its keyboard lacks stand below. `output` tells what the program wrote, `ended` the exit
 * code of a program that runs alone in it; `enter` types a text and presses Enter.
 */
const props = defineProps({
  path: { type: String, default: "" },
  disconnectedLabel: { type: String, default: "disconnected" },
})
const emit = defineEmits(["state", "output", "ended"])

const FONT = "'Consolas NF', 'CaskaydiaCove NF', 'JetBrainsMono NF', 'FiraCode NF', 'JetBrains Mono', 'Fira Code', Consolas, monospace"

/** What each key sends; an arrow sends the end of its sequence, whose start the program chooses. */
const KEYS = [
  { name: "Esc", sends: "\x1b" },
  { name: "Tab", sends: "\t" },
  { name: "Ctrl+C", sends: "\x03" },
  { name: "←", arrow: "D" },
  { name: "↑", arrow: "A" },
  { name: "↓", arrow: "B" },
  { name: "→", arrow: "C" },
]

const theme = useThemeStore()
const { isCompact } = useDensity()
const { byFinger } = useShellKind()
const { t } = useI18n()
const areaEl = ref(null)
const termEl = ref(null)
const { told, onFrameKey } = useTakesKeys({ area: areaEl, frame: termEl, take: () => term?.focus() })
let term = null
let fit = null
let ws = null
let observer = null
let disposed = false
let over = false

/** Whether keys go into `el` now, which a terminal that opens leaves alone. */
const writes = (el) => Boolean(el?.matches?.("input, textarea, [contenteditable=true]"))

const openLink = (_event, address) => openExternal(address)

function send(msg) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg))
}

function press({ sends, arrow }) {
  const start = term?.modes.applicationCursorKeysMode ? "\x1bO" : "\x1b["
  send({ type: "input", data: sends || start + arrow })
}

function enter(text) {
  term?.paste(text)
  send({ type: "input", data: "\r" })
}

function connect() {
  if (!props.path || ws || disposed) return
  const socket = openSocket(props.path)
  ws = socket
  emit("state", "connecting")
  socket.onopen = () => {
    if (ws !== socket) return
    emit("state", "open")
    if (term) send({ type: "resize", rows: term.rows, cols: term.cols })
  }
  socket.onmessage = (ev) => {
    if (ws !== socket) return
    try {
      const msg = JSON.parse(ev.data)
      if (msg.type === "output") {
        term?.write(msg.data)
        emit("output", msg.data)
      } else if (msg.type === "ended") {
        over = true
        emit("ended", msg.code)
      } else if (msg.type === "error") term?.write(`\r\n\x1b[31m${msg.data}\x1b[0m\r\n`)
    } catch {
      /* non-JSON frames are ignored */
    }
  }
  socket.onclose = () => {
    if (ws !== socket) return
    ws = null
    emit("state", "closed")
    if (!over) term?.write(`\r\n\x1b[33m[${props.disconnectedLabel}]\x1b[0m\r\n`)
  }
}

function disconnect() {
  const socket = ws
  if (!socket) return
  ws = null
  try {
    socket.close()
  } catch {
    /* already closing */
  }
  emit("state", "closed")
}

onMounted(async () => {
  term = new Terminal({ allowProposedApi: true, linkHandler: { activate: openLink }, cursorBlink: true, fontSize: 13, fontFamily: FONT, theme: terminalTheme(theme.dark) })
  fit = new FitAddon()
  term.loadAddon(fit)
  term.loadAddon(new Unicode11Addon())
  term.loadAddon(new WebLinksAddon(openLink))
  term.unicode.activeVersion = "11"
  if (document.fonts?.ready) await document.fonts.ready
  if (disposed || !termEl.value) return
  term.open(termEl.value)
  term.textarea.tabIndex = -1
  fit.fit()
  term.onData((data) => send({ type: "input", data }))
  term.onResize(({ rows, cols }) => send({ type: "resize", rows, cols }))
  if (typeof ResizeObserver !== "undefined") {
    observer = new ResizeObserver(() => fit?.fit())
    observer.observe(termEl.value)
  }
  connect()
  if (!isCompact.value && !writes(document.activeElement)) term.focus()
})

watch(
  () => theme.dark,
  (dark) => {
    if (term) term.options.theme = terminalTheme(dark)
  },
)
watch(
  () => props.path,
  () => {
    disconnect()
    term?.reset()
    connect()
  },
)

onUnmounted(() => {
  disposed = true
  disconnect()
  observer?.disconnect()
  term?.dispose()
  term = null
})

defineExpose({ connect, enter })
</script>
