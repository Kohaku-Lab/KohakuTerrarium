import { nextTick } from "vue"

import { withSpoken } from "@/features/voice/hearing/withSpoken"
import { useVoiceInput } from "@/features/voice/hearing/useVoiceInput"

/**
 * Speaking into a text field of its own, whose text is the ref `text`: `box()` is its
 * textarea, `place` names it for a recording that is not written down yet, `names()` are
 * what the user may say.
 */
export function useVoiceBox({ text, box, place, names = () => ({ names: [] }) }) {
  function write(_, said) {
    const before = text.value
    const field = box()
    const at = field ? [field.selectionStart, field.selectionEnd] : [before.length, before.length]
    const put = withSpoken(before, said, at)
    text.value = put.text
    nextTick(() => field?.setSelectionRange(put.end, put.end))
    const stands = () => text.value === put.text
    return { stands, undo: () => stands() && (text.value = before) }
  }
  return useVoiceInput({ place: () => place, names, write })
}
