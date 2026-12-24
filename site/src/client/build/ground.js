import { all, pick } from './pick.js'

/** Choosing a thing lights its root and every layer from there down. */
export function ground(section) {
  const layers = all('.layer', section)
  for (const button of all('.things button', section)) {
    button.addEventListener('click', () => {
      pick(section, 'thing', button.dataset.thing)
      layers.forEach((layer, i) => layer.classList.toggle('used', i >= Number(button.dataset.depth)))
    })
  }
}
