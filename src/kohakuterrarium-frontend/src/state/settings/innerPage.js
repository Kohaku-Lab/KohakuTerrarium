import { inject, onBeforeUnmount, provide, shallowRef, toValue, watch } from "vue"

import { useBackClose } from "@/platform/navigation/useBackClose"

const INNER = Symbol("settings-inner-page")

/** The page open inside a section, for the phone's page bar: a ref to `{ title, back }` or null. */
export function provideInnerPage() {
  const inner = shallowRef(null)
  provide(INNER, inner)
  return inner
}

/**
 * While `isOpen`, the section shows a page of its own: the phone's page bar
 * carries `title` (the section's name when empty), and Back calls `back`, `levels` times
 * until the page is left.
 */
export function useInnerPage({ title = "", back, isOpen, levels = 1 }) {
  const bar = inject(INNER, shallowRef(null))
  let mine = null
  const show = (page) => {
    if (page || bar.value === mine) bar.value = page
    mine = page
  }
  watch(
    [() => Boolean(toValue(isOpen)), () => toValue(title)],
    ([open, name]) => show(open ? { title: name, back } : null),
    { immediate: true },
  )
  onBeforeUnmount(() => show(null))
  useBackClose(back, isOpen, levels)
}
