/** Writing the sentence that says what a part is for, when it has none. */

import { computed, ref, watch } from "vue"

import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * `field` is a ref for the element with its text field. `write` goes there where `mayWrite()`,
 * and begins a sentence to the keeper where `inCode()`; it is null where neither holds.
 */
export function useSaying({ name, mayWrite, inCode = () => false }) {
  const { t } = useI18n()
  const { saying, tell } = useDesign()
  const field = ref(null)

  function focus() {
    const text = field.value?.querySelector("textarea")
    text?.scrollIntoView?.({ block: "center" })
    text?.focus({ preventScroll: true })
  }
  const write = computed(() => {
    if (mayWrite()) return focus
    return inCode() ? () => tell(t("part.unsaid.tell", { name })) : null
  })
  watch(
    [write, field],
    () => {
      if (!saying.value || !field.value || write.value !== focus) return
      saying.value = false
      focus()
    },
    { immediate: true, flush: "post" },
  )
  return { field, write }
}
