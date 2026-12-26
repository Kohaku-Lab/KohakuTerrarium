/** What the page brought along for its script, and its words: `t(key, values)`. */
export const pageData = JSON.parse(document.getElementById('page-data').textContent)

export const t = (key, values = {}) => pageData.words[key].replace(/\{(\w+)\}/g, (_, name) => values[name])

/** The word below a creature for each state. */
export const STATES = { idle: t('state.idle'), working: t('state.working'), waiting: t('state.waiting') }

/** The line above a jar, from the creatures in it. */
export const jarName = ({ length: n }) => (n ? t(n === 1 ? 'group.one' : 'group.many', { n }) : '')
