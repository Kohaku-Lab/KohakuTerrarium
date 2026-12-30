"""What ``kt triage`` says in the terminal."""

from kohakuterrarium.utils.wording.sentences import Table, speaker

WORDS: Table = {
    "Which agent shall look for the fault?": (
        "要讓哪個 agent 來找問題？",
        "让哪个 Agent 来找问题？",
        "どのエージェントに原因を調べさせますか？",
        "어느 에이전트에게 문제를 찾게 할까요?",
        "Welcher Agent soll den Fehler suchen?",
    ),
    "No agent was started.": (
        "沒有啟動任何 agent。",
        "没有启动任何 Agent。",
        "エージェントは起動していません。",
        "에이전트를 시작하지 않았습니다.",
        "Es wurde kein Agent gestartet.",
    ),
    "Claude Code, Codex and Antigravity were not found on PATH.": (
        "在 PATH 裡找不到 Claude Code、Codex 或 Antigravity。",
        "在 PATH 里找不到 Claude Code、Codex 或 Antigravity。",
        "PATH に Claude Code、Codex、Antigravity が見つかりません。",
        "PATH에서 Claude Code, Codex, Antigravity를 찾을 수 없습니다.",
        "Claude Code, Codex und Antigravity sind nicht im PATH.",
    ),
    "Starting {agent}. It will ask what went wrong.": (
        "正在啟動 {agent}，它會問你出了什麼問題。",
        "正在启动 {agent}，它会问你出了什么问题。",
        "{agent} を起動します。何が起きたかを聞かれます。",
        "{agent}를 시작합니다. 무엇이 잘못됐는지 물어볼 것입니다.",
        "{agent} startet und fragt gleich, was nicht geht.",
    ),
    "{agent} ended with code {code}.": (
        "{agent} 結束了，exit code {code}。",
        "{agent} 结束了，退出码 {code}。",
        "{agent} はコード {code} で終了しました。",
        "{agent}가 코드 {code}(으)로 끝났습니다.",
        "{agent} endete mit Code {code}.",
    ),
    "Several agents are installed. Name one:": (
        "裝了好幾個 agent，請指定一個：",
        "装了好几个 Agent，请指定一个：",
        "複数のエージェントがあります。一つ指定してください：",
        "에이전트가 여러 개 설치되어 있습니다. 하나를 지정하세요:",
        "Mehrere Agenten sind installiert. Nenne einen:",
    ),
    "Any coding agent can do it: open it in this folder": (
        "任何寫程式的 agent 都可以：在這個資料夾裡打開它",
        "任何编程 Agent 都可以：在这个文件夹里打开它",
        "どのコーディングエージェントでもできます。このフォルダーで開き、",
        "어떤 코딩 에이전트로도 할 수 있습니다. 이 폴더에서 열고",
        "Jeder Coding-Agent kann das: Öffne ihn in diesem Ordner",
    ),
    "and give it this message:": (
        "並傳給它這段話：",
        "并发给它这段话：",
        "次のメッセージを送ってください：",
        "다음 메시지를 보내세요:",
        "und gib ihm diese Nachricht:",
    ),
    "{command} was not found on PATH.": (
        "在 PATH 裡找不到 {command}。",
        "在 PATH 里找不到 {command}。",
        "PATH に {command} が見つかりません。",
        "PATH에서 {command}을(를) 찾을 수 없습니다.",
        "{command} ist nicht im PATH.",
    ),
    "{command} does not start: {error}": (
        "{command} 無法啟動：{error}",
        "{command} 无法启动：{error}",
        "{command} を起動できません：{error}",
        "{command}을(를) 시작할 수 없습니다: {error}",
        "{command} startet nicht: {error}",
    ),
}

say = speaker(WORDS)

__all__ = ["WORDS", "say"]
