/**
 * Lets a page draw itself and then stand still, for a small picture of it:
 * `after` ms after it has loaded, or `latest` ms after it began, its timers, frames,
 * animations and media stop, and pictures that did not load are not shown. It takes neither the focus nor the scroll position.
 *
 * The app frame gets this function as text, so it uses nothing outside itself.
 */
export function restPage(win, { after = 1200, latest = 8000 } = {}) {
  const { document: doc, setTimeout: wait } = win
  const timers = new Set()
  let resting = false

  for (const name of ["setTimeout", "setInterval"]) {
    const start = win[name]
    win[name] = (...asked) => {
      if (resting) return 0
      const id = start.apply(win, asked)
      timers.add(id)
      return id
    }
  }
  const nextFrame = win.requestAnimationFrame
  win.requestAnimationFrame = (draw) => (resting ? 0 : nextFrame.call(win, draw))
  win.HTMLElement.prototype.focus = () => {}
  win.Element.prototype.scrollIntoView = () => {}

  const rest = () => {
    if (resting) return
    resting = true
    timers.forEach((id) => win.clearTimeout(id))
    const still = doc.createElement("style")
    still.textContent = "*,*::before,*::after{animation-play-state:paused!important}"
    doc.head.append(still)
    doc.querySelectorAll("svg").forEach((svg) => svg.pauseAnimations?.())
    doc.querySelectorAll("img").forEach((img) => {
      if (!img.naturalWidth) img.style.visibility = "hidden"
    })
    doc.querySelectorAll("video,audio").forEach((one) => one.pause())
  }
  win.addEventListener("load", () => wait.call(win, rest, after))
  wait.call(win, rest, latest)
}
