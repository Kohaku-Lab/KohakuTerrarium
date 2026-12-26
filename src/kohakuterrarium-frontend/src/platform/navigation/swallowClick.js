const CLICK_AFTER_MS = 100

/** Drop the click that comes of lifting this finger, wherever it lands: a sheet or menu may lie there by now. */
export function swallowClick() {
  const stop = (event) => {
    event.preventDefault()
    event.stopPropagation()
    done()
  }
  const lifted = () => setTimeout(done, CLICK_AFTER_MS)
  const ways = { click: stop, pointerdown: done, pointerup: lifted, pointercancel: lifted }
  function done() {
    for (const [name, way] of Object.entries(ways)) window.removeEventListener(name, way, true)
  }
  for (const [name, way] of Object.entries(ways)) window.addEventListener(name, way, true)
}
