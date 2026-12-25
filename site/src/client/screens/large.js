/** Shows one picture over the whole page: all of it where there is room, else in its real size, to be moved with the finger. */
export function openLarge(view, close) {
  const dialog = document.createElement('dialog')
  const button = document.createElement('button')
  const picture = view.firstElementChild.cloneNode(true)
  dialog.className = 'large-view'
  button.type = 'button'
  button.className = 'button'
  button.textContent = close
  dialog.append(button, picture)
  dialog.addEventListener('close', () => dialog.remove())
  dialog.addEventListener('click', ({ target }) => (target === dialog || target === button) && dialog.close())
  document.body.append(dialog)
  dialog.showModal()
  picture.scrollLeft = (view.dataset.at ?? 0.5) * picture.scrollWidth - picture.clientWidth / 2
}
