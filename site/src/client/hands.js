import { t } from './data.js'

const PLAY = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.5v11l9-5.5z"/></svg>'
const PAUSE = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 2.5h3v11h-3zM9.5 2.5h3v11h-3z"/></svg>'

/** A button that starts and stops something that moves. Returns what shows whether it plays. */
export function playButton(button, toggle) {
  button.classList.add('playing')
  button.addEventListener('click', toggle)
  return (playing) => (button.innerHTML = `${playing ? PAUSE : PLAY}${t(playing ? 'play.pause' : 'play.play')}`)
}

/** Does something once `part` is less than a screen away. */
export function near(part, act) {
  new IntersectionObserver((entries, watcher) => {
    if (!entries.some((entry) => entry.isIntersecting)) return
    watcher.disconnect()
    act()
  }, { rootMargin: '100%' }).observe(part)
}

/** Whoever points at a picture or reaches it with the keyboard makes it wait. */
export function waits(host, hold) {
  let [over, inside] = [false, false]
  const tell = () => hold(over || inside)
  const on = (type, act) => host.addEventListener(type, (event) => {
    act(event)
    tell()
  })
  on('pointerenter', (event) => (over = event.pointerType === 'mouse'))
  on('pointerleave', () => (over = false))
  on('focusin', (event) => (inside = event.target.matches(':focus-visible')))
  on('focusout', () => (inside = false))
}
