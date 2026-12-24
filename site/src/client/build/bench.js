import { all, pick } from './pick.js'

/** One job at a time, chosen by its tab or by a link to `#job-…`. */
export function bench(section) {
  const strip = section.querySelector('.tabs')
  const open = (job) => {
    pick(section, 'job', job)
    const tab = strip.querySelector('[aria-pressed="true"]')
    if (strip.scrollWidth > strip.clientWidth) strip.scrollLeft = tab.offsetLeft - (strip.clientWidth - tab.offsetWidth) / 2
  }
  const known = (hash) => hash.startsWith('#job-') && section.querySelector(hash)
  for (const button of all('.tabs button', section)) button.addEventListener('click', () => open(button.dataset.job))
  addEventListener('click', (event) => {
    const link = event.target.closest?.('a[href^="#job-"]')
    if (link && known(link.hash)) open(link.hash.slice(5))
  })
  if (known(location.hash)) {
    open(location.hash.slice(5))
    section.querySelector(location.hash).scrollIntoView()
  }
}
