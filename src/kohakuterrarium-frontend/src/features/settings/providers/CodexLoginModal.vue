<template>
  <el-dialog v-model="visible" :title="t('codexLogin.title')" width="min(520px, calc(100% - 2rem))" align-center :close-on-click-modal="false" @close="onCancel">
    <div v-if="phase === 'running' && !signIn" class="flex flex-col items-center gap-3 py-6 kt-text-body text-warm-500">
      <span class="i-carbon-renew text-2xl text-amber kohaku-pulse" aria-hidden="true" />
      <span>{{ t("codexLogin.starting") }}</span>
    </div>

    <div v-else-if="phase === 'running'" class="flex flex-col gap-3">
      <SignInCard :key="signIn.url" :sign-in="signIn" @by-code="start('code')" />
      <p class="m-0 flex items-start gap-2 kt-text-caption leading-5 text-warm-500">
        <span class="i-carbon-time text-warm-400 shrink-0 mt-1" aria-hidden="true" />
        <span
          >{{ t("codexLogin.waiting") }}<template v-if="signIn.code">{{ " " + t("codexLogin.expiresIn", { minutes: Math.round(signIn.seconds / 60) }) }}</template></span
        >
      </p>
    </div>

    <div v-if="phase === 'success'" class="flex items-center gap-2 py-2 kt-text-body text-sage-ink font-medium">
      <span class="i-carbon-checkmark-filled kt-text-title" aria-hidden="true" />
      <span>{{ t("codexLogin.success") }}</span>
    </div>

    <div v-if="phase === 'error'" class="flex items-start gap-2 py-2 kt-text-body text-coral">
      <span class="i-carbon-warning-alt-filled kt-text-title shrink-0 mt-0.5" aria-hidden="true" />
      <span class="break-words whitespace-pre-line">{{ t("codexLogin.failed", { error: errorMessage }) }}</span>
    </div>

    <template #footer>
      <el-button v-if="phase === 'error'" size="small" type="primary" @click="start()">
        <span class="i-carbon-renew kt-text-caption mr-1" aria-hidden="true" />
        {{ t("codexLogin.retry") }}
      </el-button>
      <el-button v-if="phase === 'error' && onHost" size="small" data-test="codex-other-way" @click="otherWay">{{ t("setup.connect") }}</el-button>
      <el-button size="small" @click="onCancel">
        {{ phase === "success" ? t("codexLogin.close") : t("codexLogin.cancel") }}
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onUnmounted, ref, watch } from "vue"

import SignInCard from "@/features/setup/screen/SignInCard.vue"
import { useHostsStore } from "@/platform/hosts/hosts"
import { hostHeaders } from "@/platform/api/hostHeaders"
import { inPageLanguage } from "@/platform/api/said"
import { useI18n } from "@/platform/i18n/i18n"
import { besideServer } from "@/platform/hosts/sameComputer"
import { connectModel } from "@/state/setup/state"

/**
 * The Codex sign-in on `node`: in the browser where that comes back to the
 * computer of KT, with a code everywhere else and on request.
 */
const props = defineProps({
  open: { type: Boolean, default: false },
  node: { type: String, default: "_host" },
})
const emit = defineEmits(["close", "done"])

const hosts = useHostsStore()
const { t } = useI18n()

const signIn = ref(null) // {url, code?, seconds?}
const phase = ref("idle") // idle | running | success | error
const errorMessage = ref("")

let abortController = null
let closing = null

const visible = computed({
  get: () => props.open,
  set: (v) => {
    if (!v) onCancel()
  },
})

const onHost = computed(() => !props.node || props.node === "_host")

function loginUrl(way) {
  const query = new URLSearchParams({ way })
  if (!onHost.value) query.set("node", props.node)
  return `${hosts.activeHost?.url || ""}/api/settings/codex-login-stream?${query}`
}

function stop() {
  clearTimeout(closing)
  abortController?.abort()
  abortController = null
}

/** Begin anew; without a `way` the place of the browser decides. */
async function start(way = onHost.value && besideServer(hosts.activeHost) ? "browser" : "code") {
  stop()
  const mine = (abortController = new AbortController())
  signIn.value = null
  errorMessage.value = ""
  phase.value = "running"
  try {
    const resp = await fetch(loginUrl(way), {
      method: "POST",
      headers: { "Content-Type": "application/json", ...hostHeaders(hosts.loginHost) },
      signal: mine.signal,
    })
    if (!resp.ok) {
      fail(t("codexLogin.httpError", { status: resp.status, body: await resp.text() }))
      return
    }
    for await (const event of eventsOf(resp.body)) {
      if (abortController !== mine) return
      take(event)
    }
    if (abortController === mine && phase.value === "running") fail(t("setup.unreachable"))
  } catch (err) {
    if (abortController === mine) fail(err?.message || String(err))
  }
}

async function* eventsOf(body) {
  const reader = body.getReader()
  const decoder = new TextDecoder("utf-8")
  let buffer = ""
  while (true) {
    const { done, value } = await reader.read()
    if (done) return
    const lines = (buffer + decoder.decode(value, { stream: true })).split("\n")
    buffer = lines.pop()
    for (const line of lines) if (line.trim()) yield JSON.parse(line)
  }
}

function take(event) {
  switch (event.event) {
    case "browser_url":
      signIn.value = { url: event.url }
      break
    case "device_code":
      signIn.value = {
        url: event.verification_url,
        code: event.user_code,
        seconds: event.expires_in || 0,
      }
      break
    case "completed":
      phase.value = "success"
      emit("done", { expiresAt: event.expires_at })
      closing = setTimeout(() => emit("close"), 1200)
      break
    case "error":
      fail(inPageLanguage(event, "message"))
  }
}

function fail(message) {
  phase.value = "error"
  errorMessage.value = message
}

function onCancel() {
  stop()
  emit("close")
}

/** The page to connect a model says why it failed and has every other way. */
function otherWay() {
  onCancel()
  connectModel()
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) start()
    else stop()
  },
  { immediate: true },
)

onUnmounted(stop)
</script>
