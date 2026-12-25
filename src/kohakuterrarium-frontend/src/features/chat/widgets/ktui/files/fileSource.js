/**
 * Files a kt.ui component names in ``src``: read through the host's reader,
 * which decides what the conversation may read. What a file holds stays inside
 * the component: it never enters block state, expressions or messages.
 */

import { computed, inject, onBeforeUnmount, ref, watch } from "vue"

import { useKtUi } from "@/features/chat/widgets/ktui/live/context.js"
import { safeImageSrc } from "@/features/chat/widgets/ktui/live/runtime.js"
import { UI_FILES_KEY, isFilePath } from "@/features/files/uiFiles"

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
