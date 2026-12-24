/** Pictures, videos and sounds the page names by an address of KT: their bytes come through `fetch`. */

import { askedOf } from './address.mjs'

const MEDIA = 'img, video, audio, source'

export function showMedia({ fetch, root = document } = {}) {
  // By element: the address it was given, and the work on it.
  const shown = new WeakMap()
  const forget = new FinalizationRegistry((state) => drop(state))
  const seen = new IntersectionObserver((entries) => {
    for (const { target, isIntersecting } of entries) if (isIntersecting) begin(target)
  })
  const native = new Map()

  function drop(state) {
    state.asking?.abort()
    if (state.blob) URL.revokeObjectURL(state.blob)
    state.asking = state.blob = null
  }

  function put(element, value) {
    native.get(element.constructor).set.call(element, value)
    if (element.tagName === 'SOURCE') element.parentElement?.load?.()
  }

  async function begin(element) {
    seen.unobserve(element)
    const state = shown.get(element)
    if (!state || state.asking || state.blob) return
    const asking = (state.asking = new AbortController())
    try {
      const answer = await fetch(state.address, { signal: asking.signal })
      if (!answer.ok) throw new Error(`${answer.status}`)
      const blob = await answer.blob()
      if (asking.signal.aborted) return
      state.blob = URL.createObjectURL(blob)
      put(element, state.blob)
    } catch {
      if (!asking.signal.aborted) element.dispatchEvent(new Event('error'))
    }
  }

  /** Show `address` in `element`; false when the page loads it itself. */
  function show(element, address) {
    const before = shown.get(element)
    if (before) {
      if (before.address === address) return true
      drop(before)
      forget.unregister(element)
      shown.delete(element)
      seen.unobserve(element)
    }
    const asked = address && askedOf(address)
    if (!asked?.startsWith('/')) return false
    const state = { address, asking: null, blob: null }
    shown.set(element, state)
    forget.register(element, state, element)
    // A video or a list of pictures is fetched once it comes into view.
    if (element instanceof HTMLMediaElement || element.loading === 'lazy') seen.observe(element)
    else void begin(element)
    return true
  }

  for (const Kind of [HTMLImageElement, HTMLVideoElement, HTMLAudioElement, HTMLSourceElement]) {
    const owner = Object.hasOwn(Kind.prototype, 'src') ? Kind.prototype : HTMLMediaElement.prototype
    const src = Object.getOwnPropertyDescriptor(owner, 'src')
    native.set(Kind, src)
    Object.defineProperty(Kind.prototype, 'src', {
      configurable: true,
      enumerable: true,
      get() {
        const state = shown.get(this)
        return state ? new URL(state.address, window.location.href).href : src.get.call(this)
      },
      set(value) {
        if (!show(this, String(value))) src.set.call(this, value)
      },
    })
    const setAttribute = Kind.prototype.setAttribute
    Kind.prototype.setAttribute = function (name, value) {
      if (name === 'src') this.src = value
      else setAttribute.call(this, name, value)
    }
  }

  function look(node) {
    if (node.nodeType !== 1) return
    for (const element of [...(node.matches(MEDIA) ? [node] : []), ...node.querySelectorAll(MEDIA)]) {
      const address = element.getAttribute('src')
      if (address && !shown.has(element)) show(element, address)
    }
  }
  // Elements the page writes as text come without a call of the setters.
  new MutationObserver((changes) => changes.forEach(({ addedNodes }) => addedNodes.forEach(look))).observe(root, {
    childList: true,
    subtree: true,
  })
}
