import { figure } from '../../figures/pictures.mjs'
import printed from '../../data/printed.json' with { type: 'json' }
import { plain } from '../../words/index.mjs'
import { actor, escape } from '../bits.mjs'
import { length, marked, read, source } from './source.mjs'

const clerk = (state = 'working') => ['clerk', state]
/** The jobs of both groups: docs page, the creatures in the picture, what connects them (`tag`), and how it is started (`run`). */
const JOBS = {
  python: {
    ask: { doc: 'guides/programmatic-usage', scene: [clerk()] },
    watch: { doc: 'guides/programmatic-usage', scene: [clerk()] },
    tool: { doc: 'tutorials/first-custom-tool', scene: [clerk()] },
    plugin: { doc: 'tutorials/first-plugin', scene: [clerk('waiting')] },
    two: { doc: 'guides/terrariums', scene: [['writer', 'idle'], '#drafts', ['editor', 'working']] },
    chain: { doc: 'guides/composition', scene: [['writer', 'working'], '>> fits'] },
    later: { doc: 'guides/sessions', scene: [clerk('idle'), 'clerk.kohakutr', clerk()] },
  },
  outside: {
    service: { doc: 'guides/programmatic-usage', scene: ['POST /ask', clerk()], run: '$ curl -X POST "localhost:8000/ask?text=Which plants like shade?"' },
    http: { doc: 'reference/http', scene: ['WebSocket', clerk()], run: '$ node ask.mjs', language: 'js' },
    mcp: { doc: 'guides/mcp', scene: [clerk(), 'MCP'], run: 'Can I sell five ferns?', language: 'yaml', also: 'job.mcp.also' },
    host: { doc: 'guides/serving', scene: ['127.0.0.1:8001', clerk('idle')] },
  },
}
const FIRST = 'ask'

function codeOf(name, t) {
  if (name === 'mcp') return marked('creatures/stocked/config.yaml').mcp
  if (name === 'host') return ['start', 'status', 'stop'].map((word) => `${`kt serve ${word}`.padEnd(18)}# ${plain(t(`job.host.${word}`))}`).join('\n')
  return read(`${name}.${JOBS.outside[name]?.language === 'js' ? 'mjs' : 'py'}`).trimEnd()
}

const who = (asset, [name, state]) => actor(figure(asset, name, { size: 96, state }), name, state)

function sheet([name, { doc, scene, run, language = 'python', also }], t, code, asset) {
  const start = run ? `<i class="rem">${escape(run)}</i>\n` : ''
  const result = printed.jobs[name] ? `<div class="printed"><h4>${t('bench.out')}</h4><pre tabindex="0">${start}${escape(printed.jobs[name].trim())}</pre></div>` : ''
  const picture = scene.map((item) => (typeof item === 'string' ? `<span class="tag">${escape(item)}</span>` : who(asset, item))).join('')
  return `<article id="job-${name}" data-job="${name}"${name === FIRST ? ' class="on"' : ''}><div class="job-head"><div><h3>${t(`job.${name}`)}</h3><p>${t(`job.${name}.p`)}</p></div><div class="scene">${picture}</div></div>${source(codeOf(name, t), language, plain(t('bench.code')))}${result}<p class="go"><a href="/${code}/docs/${doc}">${t('bench.docs')}</a>${also ? ` ${t(also)}` : ''}</p></article>`
}

/** One piece of code for each job, one of them in view. */
export function bench(t, code, asset) {
  const long = (name) => (name === 'host' ? t('build.line') : length(codeOf(name, t), t))
  const tabs = Object.entries(JOBS).map(([group, jobs]) => `<b class="kind">${t(`bench.${group}`)}</b>${Object.keys(jobs).map((name) => `<button type="button" data-job="${name}" aria-pressed="${name === FIRST}">${t(`job.${name}`)} <small>${long(name)}</small></button>`).join('')}`)
  const sheets = Object.values(JOBS).flatMap((jobs) => Object.entries(jobs).map((job) => sheet(job, t, code, asset)))
  const day = new Intl.DateTimeFormat(code === 'en' ? 'en-GB' : code, { dateStyle: 'long', timeZone: 'UTC' }).format(new Date(printed.day))
  return `<section class="bench" aria-labelledby="bench-h"><header><h2 id="bench-h">${t('bench.h')}</h2><p class="lead">${t('bench.p')}</p></header>
<div class="desk"><div class="tabs" role="group" aria-label="${plain(t('bench.tabs'))}">${tabs.join('')}</div><div class="sheets">${sheets.join('\n')}</div></div>
<p class="small">${t('bench.note', { day })}</p></section>`
}
