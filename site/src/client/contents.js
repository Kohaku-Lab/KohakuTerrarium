/** Marks, in a table of contents, the part of the page that is being read. */
export function contents(nav) {
  const links = new Map([...nav.querySelectorAll('a')].map((link) => [document.getElementById(decodeURIComponent(link.hash.slice(1))), link]))
  const parts = [...links.keys()]
  let shown = null
  const mark = () => {
    const end = innerHeight + scrollY >= document.documentElement.scrollHeight - 4
    const at = end ? parts.at(-1) : parts.findLast((part) => part.getBoundingClientRect().top < innerHeight * 0.4)
    if (at === shown) return
    links.get(shown)?.removeAttribute('aria-current')
    links.get(at)?.setAttribute('aria-current', 'true')
    shown = at
  }
  let queued = 0
  addEventListener('scroll', () => {
    queued ||= requestAnimationFrame(() => {
      queued = 0
      mark()
    })
  }, { passive: true })
  mark()
}
