/** Downloads of the page: the extension asks where to and writes the file. */

import { askedOf } from './address.mjs'

export function saveDownloads(channel, { read = window.fetch.bind(window), root = document } = {}) {
  /** Save what `link` offers; false when it offers nothing to save. */
  function save(link) {
    if (!link.hasAttribute('download') || !link.href) return false
    const name = link.getAttribute('download')
    const asked = askedOf(link.href)
    if (asked) channel.tell('save', { name: name || decodeURIComponent(asked.split('?')[0].split('/').pop()), url: asked })
    else
      void read(link.href)
        .then((answer) => answer.arrayBuffer())
        .then((data) => channel.tell('save', { name, data }))
    return true
  }

  root.addEventListener('click', (event) => {
    const link = event.target?.closest?.('a[download]')
    if (link && !event.defaultPrevented && save(link)) event.preventDefault()
  })
  // The page also presses links it never puts into the document.
  const press = HTMLAnchorElement.prototype.click
  HTMLAnchorElement.prototype.click = function () {
    if (this.isConnected || !save(this)) press.call(this)
  }
}
