export const all = (query, root = document) => [...root.querySelectorAll(query)]

/** Marks the button whose `data-{name}` is `value` as chosen, and shows what belongs to it. */
export function pick(root, name, value) {
  for (const node of all(`[data-${name}]`, root)) {
    const chosen = node.dataset[name] === value
    if (node.localName === 'button') node.setAttribute('aria-pressed', chosen)
    else node.classList.toggle('on', chosen)
  }
}
