/**
 * Files a kt.ui component names in ``src``: read through the host's reader,
 * which decides what the conversation may read. What a file holds stays inside
 * the component: it never enters block state, expressions or messages.
 */

import { computed, inject, onBeforeUnmount, provide, ref, watch } from "vue"

import { useKtUi } from "./context.js"
import { safeImageSrc } from "./runtime.js"

const UI_FILES_KEY = Symbol("kt-ui-files")
const DRIVE = /^[a-z]:[\\/]/i
const SCHEME = /^[a-z][a-z\d+.-]*:/i
const ARTIFACT = /^\/api\/sessions\/[^/]+\/artifacts\/./

/** Install `{image(path, {signal}) -> url, release(url), text(path, {signal}) -> string, errorText(error)}` for the blocks below. */
export function provideUiFiles(files) {
  provide(UI_FILES_KEY, files)
}

/** Whether ``src`` is a file path: no URL, no network share, no other server route. */
export function isFilePath(src) {
  if (typeof src !== "string" || !src.trim() || /[\0-\x1f]/.test(src)) return false
  const path = src.trim()
  if (/^[\\/]{2}/.test(path)) return false
  if (SCHEME.test(path) && !DRIVE.test(path)) return false
  return !/^\/api(?:\/|$)/i.test(path) || ARTIFACT.test(path)
}

/** A path as a person reads it: a session artifact by its file name, never by its storage address. */
export function readablePath(path) {
  const text = String(path ?? "")
  return ARTIFACT.test(text) ? text.replace(/^\/api\/sessions\/[^/]+\/artifacts\//, "") : text
}

/**
 * Load ``src()`` as an ``image`` (``value`` is a URL) or as ``text``:
 * ``{value, path, error, loading}`` refs. ``refused`` is the message for a source
 * that is not a file; nothing is read until the block has finished streaming.
 */
export function useUiFile(src, kind, refused) {
  const ctx = useKtUi()
  const files = inject(UI_FILES_KEY, null)
  const value = ref("")
  const path = ref("")
  const error = ref("")
  const loading = ref(false)
  let request = null

  function drop() {
    request?.abort()
    request = null
    if (kind === "image" && value.value && path.value) files?.release(value.value)
    value.value = ""
    path.value = ""
    error.value = ""
    loading.value = false
  }

  async function load(source) {
    drop()
    if (source === null) {
      loading.value = true
      return
    }
    const direct = kind === "image" && (!files || String(source).startsWith("data:"))
    if (direct && safeImageSrc(source)) {
      value.value = source
      return
    }
    if (!files || !isFilePath(source)) {
      error.value = refused()
      return
    }
    const mine = new AbortController()
    request = mine
    loading.value = true
    try {
      const found = await files[kind](source, { signal: mine.signal })
      if (request !== mine) {
        if (kind === "image") files.release(found)
        return
      }
      path.value = source
      value.value = found
    } catch (cause) {
      if (request !== mine) return
      error.value = files.errorText(cause)
    }
    loading.value = false
  }

  const wanted = computed(() => {
    const source = src()
    const inline = typeof source === "string" && source.startsWith("data:")
    return ctx.streaming && !inline ? null : (source ?? "")
  })
  watch(wanted, load, { immediate: true })
  onBeforeUnmount(drop)
  return { value, path, error, loading }
}
