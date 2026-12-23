/**
 * What the shelf plays of the recorded sessions (`recordings.json`): the same steps in the same
 * order, without the ones a viewer does not need, and with shorter sentences.
 * An event is `[kind, who, what]`; a sentence is in English, Traditional and Simplified Chinese.
 */
const swe = [
  ['me', ['Exports break on a comma in a name. Fix it?', '名稱裡有逗號，匯出就錯位。修一下？', '名称里有逗号，导出就错位。修一下？']],
  ['on', 'root'],
  ['send', 'root', 'tasks'],
  ['off', 'root'],
  ['on', 'swe'],
  ['say', 'swe', ['The `csv` module adds the quotes.', '改用 `csv` 模組，會加上引號。', '改用 `csv` 模块，会加上引号。']],
  ['wire', 'swe', 'reviewer'],
  ['off', 'swe'],
  ['on', 'reviewer'],
  ['say', 'reviewer', ['One blocker: the line endings changed.', '有一處要修：換行變了。', '有一处要修：换行变了。']],
  ['send', 'reviewer', 'feedback'],
  ['off', 'reviewer'],
  ['on', 'swe'],
  ['say', 'swe', ['Fixed. 3 tests pass.', '修好了，3 個測試通過。', '修好了，3 个测试通过。']],
  ['wire', 'swe', 'reviewer'],
  ['off', 'swe'],
  ['on', 'reviewer'],
  ['say', 'reviewer', ['Approved.', '通過。', '通过。']],
  ['send', 'reviewer', 'results'],
  ['off', 'reviewer'],
  ['on', 'root'],
  ['say', 'root', ['The export is fixed and reviewed.', '匯出修好了，也審過了。', '导出修好了，也审过了。']],
  ['off', 'root'],
]

const research = [
  ['me', ['Which Python versions can our users rely on?', '使用者可以放心用哪些 Python 版本？', '用户可以放心用哪些 Python 版本？']],
  ['on', 'root'],
  ['send', 'root', 'questions'],
  ['off', 'root'],
  ['on', 'planner'],
  ['wire', 'planner', 'researcher'],
  ['off', 'planner'],
  ['on', 'researcher'],
  ['say', 'researcher', ['`pyproject.toml` allows 3.10 and newer.', '`pyproject.toml` 允許 3.10 以上。', '`pyproject.toml` 允许 3.10 以上。']],
  ['wire', 'researcher', 'synthesizer'],
  ['off', 'researcher'],
  ['on', 'synthesizer'],
  ['wire', 'synthesizer', 'critic'],
  ['off', 'synthesizer'],
  ['on', 'critic'],
  ['send', 'critic', 'feedback'],
  ['say', 'critic', ['Allowed is not tested.', '允許不等於測過。', '允许不等于测过。']],
  ['off', 'critic'],
  ['on', 'planner'],
  ['wire', 'planner', 'researcher'],
  ['off', 'planner'],
  ['on', 'researcher'],
  ['say', 'researcher', ['The CI starts at 3.12.', 'CI 從 3.12 開始測。', 'CI 从 3.12 开始测。']],
  ['wire', 'researcher', 'synthesizer'],
  ['off', 'researcher'],
  ['on', 'synthesizer'],
  ['wire', 'synthesizer', 'critic'],
  ['off', 'synthesizer'],
  ['on', 'critic'],
  ['send', 'critic', 'final'],
  ['off', 'critic'],
  ['on', 'root'],
  ['say', 'root', ['Only Python 3.12 and newer is tested.', '只有 Python 3.12 以上經過測試。', '只有 Python 3.12 以上经过测试。']],
  ['off', 'root'],
]

const adaptive = [
  ['me', ['Translate the welcome note into Japanese and German.', '把歡迎詞翻成日文和德文。', '把欢迎词翻成日文和德文。']],
  ['on', 'root'],
  ['say', 'root', ['Two languages, one worker. I will add one.', '兩種語言，只有一位。再加一位。', '两种语言，只有一位。再加一位。']],
  ['add', 'german'],
  ['send', 'root', 'tasks'],
  ['off', 'root'],
  ['on', 'worker-1'],
  ['on', 'german'],
  ['say', 'worker-1', ['Japanese is done.', '日文好了。', '日文好了。']],
  ['off', 'worker-1'],
  ['say', 'german', ['German is done.', '德文好了。', '德文好了。']],
  ['off', 'german'],
  ['on', 'root'],
  ['gone', 'german'],
  ['say', 'root', ['Both are in `notes/`. The team is two again.', '兩份都在 `notes/`。團隊回到兩位。', '两份都在 `notes/`。团队回到两位。']],
  ['off', 'root'],
]

const watcher = [
  ['me', ['Check the shop every minute. Tell me if it goes down.', '每分鐘看一次商店，掛了告訴我。', '每分钟看一次商店，挂了告诉我。']],
  ['on', 'general'],
  ['tool', 'general', 'bash'],
  ['say', 'general', ['It answers. I will look again every minute.', '有回應。之後每分鐘再看。', '有响应。之后每分钟再看。']],
  ['off', 'general'],
  ['timer', 'general'],
  ['on', 'general'],
  ['tool', 'general', 'bash'],
  ['say', 'general', ['The shop is down: 503, and 200 a minute ago.', '商店掛了：現在 503，一分鐘前還是 200。', '商店挂了：现在 503，一分钟前还是 200。']],
  ['off', 'general'],
]

const PLAYED = { swe_team: swe, deep_research: research, adaptive_team: adaptive, watcher }
const CODES = ['en', 'zh-TW', 'zh-CN']

/** The replay of one recording in one language. */
export const replayOf = (key, code) => (PLAYED[key] ?? []).map((event) => event.map((part) => (Array.isArray(part) ? part[CODES.indexOf(code)] : part)))
