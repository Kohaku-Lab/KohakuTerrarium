/** The installs through a package manager of the system, folded below the way that everybody can take. */
import known from '../data/managers.json' with { type: 'json' }
import { packaged } from '../coming.mjs'
import { command, escape } from './bits.mjs'

/**
 * What to type for one product (`terminal` or `app`) on one system, or nothing
 * while no package manager has it. An entry of `managers.json` is
 * `{ product, system, name, first, line }`; `first` is what has to run once before.
 */
export function managers(product, system, t, list = known) {
  const own = list.filter((entry) => entry.product === product && entry.system === system)
  if (!own.length) return ''
  const names = own.map(({ name }) => name).join(t('pkg.or'))
  const steps = own.map(({ name, first, line }) => `${own.length > 1 ? `<h4>${name}</h4>` : ''}${first ? `<p>${t('pkg.first')}</p>${command(escape(first), t)}<p>${t('pkg.then')}</p>` : ''}${command(escape(line), t)}`)
  const updates = own.some(({ first }) => first) ? `${t('pkg.updates')} ` : ''
  return `<details class="managers"><summary>${t('pkg.h', { names })}${packaged(t)}</summary>${steps.join('')}<p>${updates}${t('pkg.more')}</p></details>`
}
