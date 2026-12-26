import '../../styles/screens.css'
import { KINDS, kindFor } from './kinds.mjs'

const KEY = 'kt-screen'
const phone = matchMedia('(max-width: 719px), (pointer: coarse) and (max-height: 500px)')
const finger = matchMedia('(pointer: coarse)')
const root = document.documentElement

const own = () => (phone.matches ? 'phone' : finger.matches ? 'tablet' : 'computer')

/** What the visitor chose, here or on an earlier visit, the last choice first. */
function chosen() {
  try {
    root.dataset.screen ??= localStorage.getItem(KEY) ?? ''
  } catch {
    root.dataset.screen ??= ''
  }
  return root.dataset.screen.split(' ').filter((kind) => KINDS.includes(kind))
}

function choose(kind) {
  root.dataset.screen = [...new Set([kind, ...chosen()])].join(' ')
  try {
    localStorage.setItem(KEY, root.dataset.screen)
  } catch {
    // Without storage the choice holds until the visitor leaves.
  }
}

/** Shows every scene of the page on the visitor's device, or on the one they choose for all of them. */
export function screens(scenes = [...document.querySelectorAll('.scene')]) {
  const show = () => {
    for (const scene of scenes) {
      const kind = kindFor(scene.dataset.kinds.split(' '), { chosen: chosen(), first: scene.dataset.first, own: own() })
      if (scene.dataset.show === kind) continue
      scene.dataset.show = kind
      for (const button of scene.querySelectorAll('.choose button')) button.setAttribute('aria-pressed', button.value === kind)
    }
  }
  for (const scene of scenes) {
    scene.querySelector('.bar').hidden = false
    scene.querySelector('.choose')?.addEventListener('click', ({ target }) => {
      if (!target.value) return
      choose(target.value)
      const top = scene.getBoundingClientRect().top
      show()
      scrollBy({ top: scene.getBoundingClientRect().top - top, behavior: 'instant' })
    })
  }
  phone.addEventListener('change', show)
  finger.addEventListener('change', show)
  show()
}
