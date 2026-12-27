// Texts of a creature that becomes two: the dialog, taking the second one back, its line in the graph.
export default {
  en: {
    "chat.fileNote.beganAsBud":
      "From here on this is a bud of {of}. What is above was said with {of}.",
    "chat.fileNote.budWorksIn": "It works in {folder}, on the branch {branch}.",
    "budding.menu": "Become two…",
    "budding.fromHere":
      "{name} becomes two from here: a second one that knows everything up to this answer",
    "budding.title": "{name} becomes two",
    "budding.make": "Become two",
    "budding.name": "Name of the new one",
    "budding.knows": "It knows",
    "budding.everything": "Everything up to now, with the same settings and notes",
    "budding.upTo": "Everything up to this answer: “{answer}”",
    "budding.upToHere": "Everything up to this answer",
    "budding.folder": "It works in",
    "budding.folder.own": "A copy of its own",
    "budding.folder.same": "The same folder",
    "budding.folder.ownMeans":
      "On a Git branch of its own. What is not committed comes along; its work comes back by a merge, which you are asked about.",
    "budding.folder.sameMeans": "Both change the same files.",
    "budding.why.not_a_repository":
      "The same folder: it is no Git project, so there is no copy. Both change the same files.",
    "budding.why.no_git":
      "The same folder: Git is not installed, so there is no copy. Both change the same files.",
    "budding.why.no_commit":
      "The same folder: nothing is committed yet, so there is no copy. Both change the same files.",
    "budding.why.sandbox":
      "The same folder: its sandbox keeps it there. Both change the same files.",
    "budding.why.limited":
      "The same folder: this account starts no programs, so there is no copy. Both change the same files.",
    "budding.task": "To the new one",
    "budding.word": "To {name}",
    "budding.optional": "may stay empty",
    "budding.wires":
      "It hears the channels {name} hears. The output wires stay with {name}, so that no result arrives twice.",
    "budding.cannot.outside":
      "{name} runs outside KT: its conversation is not here, so it cannot become two.",
    "budding.cannot.program":
      "{name} is run by another program, which keeps the conversation itself. KT could copy only half of it, so it cannot become two.",
    "budding.cannot.unsaved": "{name} is not saved in a session, so there is no past to share.",
    "budding.cannot.older":
      "The KohakuTerrarium on the machine of {name} is older and does not know how: update it there.",
    "budding.made": "{name} is there now",
    "budding.worksIn": "It works in a copy of its own, on the branch {branch}.",
    "budding.left":
      "New files that Git does not know yet and that are too large to copy: {count}. They are only in the first folder.",
    "budding.giveBack": "Give back to {of}",
    "budding.givesBack": "{name} writes down what {of} should know, then it leaves",
    "budding.copyStays": "{name} left changes behind",
    "budding.copyWhere":
      "They are not all in the project: they stay in {folder}, on the branch {branch}.",
    "budding.cameOutOf": "Came out of {name}",
    "graph.layer.buds": "Who came out of whom",
    "graph.line.bud": "{target} came out of {source} and knows its past",
    "graph.edge.kind.bud": "Came out of",
    "graph.edge.explain.bud":
      "The target came out of the source and has the same past. Nothing is sent along this line.",
  },
  "zh-TW": {
    "chat.fileNote.beganAsBud": "從這裡開始是分化自 {of} 的生物。上面的對話是和 {of} 說的。",
    "chat.fileNote.budWorksIn": "它在 {folder} 工作，分支 {branch}。",
    "budding.menu": "分化成兩隻…",
    "budding.fromHere": "{name} 從這裡分化：新的那隻知道到這個回答為止的一切",
    "budding.title": "{name} 分化成兩隻",
    "budding.make": "分化",
    "budding.name": "新的那隻的名字",
    "budding.knows": "它知道",
    "budding.everything": "到現在為止的一切，設定和筆記也相同",
    "budding.upTo": "到這個回答為止的一切：「{answer}」",
    "budding.upToHere": "到這個回答為止的一切",
    "budding.folder": "它的工作位置",
    "budding.folder.own": "自己的一份副本",
    "budding.folder.same": "同一個資料夾",
    "budding.folder.ownMeans":
      "在它自己的 Git 分支上。還沒 commit 的也會帶過去；成果會用合併拿回來，合併前會問你。",
    "budding.folder.sameMeans": "兩隻會改到同一批檔案。",
    "budding.why.not_a_repository":
      "同一個資料夾：這裡不是 Git 專案，沒有另一份副本。兩隻會改到同一批檔案。",
    "budding.why.no_git": "同一個資料夾：沒有安裝 Git，沒有另一份副本。兩隻會改到同一批檔案。",
    "budding.why.no_commit":
      "同一個資料夾：還沒有任何 commit，沒有另一份副本。兩隻會改到同一批檔案。",
    "budding.why.sandbox": "同一個資料夾：沙箱把它留在這裡。兩隻會改到同一批檔案。",
    "budding.why.limited":
      "同一個資料夾：這個帳號不能執行程式，沒有另一份副本。兩隻會改到同一批檔案。",
    "budding.task": "對新的那隻說",
    "budding.word": "對 {name} 說",
    "budding.optional": "可以不填",
    "budding.wires": "它聽得到 {name} 聽的頻道。交接線留在 {name} 那邊，同一個結果才不會送兩次。",
    "budding.cannot.outside": "{name} 在 KT 外面執行：它的對話不在這裡，所以不能分化。",
    "budding.cannot.program":
      "{name} 由另一個程式執行，對話存在那個程式裡。KT 只能複製一半，所以不能分化。",
    "budding.cannot.unsaved": "{name} 沒有存成對話紀錄，沒有可以共用的過去。",
    "budding.cannot.older":
      "{name} 那台電腦上的 KohakuTerrarium 版本較舊，還不會分化：請在那邊更新。",
    "budding.made": "{name} 來了",
    "budding.worksIn": "它在自己的副本裡工作，分支 {branch}。",
    "budding.left": "Git 還不認得、又太大而沒有複製的新檔案：{count} 個。它們只在原本的資料夾裡。",
    "budding.giveBack": "收回到 {of}",
    "budding.givesBack": "{name} 會寫下 {of} 該知道的，然後離開",
    "budding.copyStays": "{name} 留下了改動",
    "budding.copyWhere": "這些改動還沒有全部進專案，留在 {folder}，分支 {branch}。",
    "budding.cameOutOf": "分化自 {name}",
    "graph.layer.buds": "分化",
    "graph.line.bud": "{target} 分化自 {source}，知道它的過去",
    "graph.edge.kind.bud": "分化自",
    "graph.edge.explain.bud": "目標是從來源分化出來的，帶著同樣的過去。這條線上不傳任何東西。",
  },
  "zh-CN": {
    "chat.fileNote.beganAsBud": "从这里起，它是从 {of} 分化出的芽体。上面的内容是和 {of} 说的。",
    "chat.fileNote.budWorksIn": "它在 {folder} 工作，分支 {branch}。",
    "budding.menu": "分化成两只…",
    "budding.fromHere": "{name} 从这里分化：新的那只知道到这个回答为止的一切",
    "budding.title": "{name} 分化成两只",
    "budding.make": "分化",
    "budding.name": "新的那只的名字",
    "budding.knows": "它知道",
    "budding.everything": "到现在为止的一切，设置和笔记也相同",
    "budding.upTo": "到这个回答为止的一切：“{answer}”",
    "budding.upToHere": "到这个回答为止的一切",
    "budding.folder": "它在哪里工作",
    "budding.folder.own": "自己的一份副本",
    "budding.folder.same": "同一个文件夹",
    "budding.folder.ownMeans":
      "在它自己的 Git 分支上。没提交的改动也会带过去；成果用合并拿回来，合并前会问你。",
    "budding.folder.sameMeans": "两只会改到同一批文件。",
    "budding.why.not_a_repository":
      "同一个文件夹：这里不是 Git 仓库，没法另开副本。两只会改到同一批文件。",
    "budding.why.no_git": "同一个文件夹：没有安装 Git，没法另开副本。两只会改到同一批文件。",
    "budding.why.no_commit": "同一个文件夹：还没有任何提交，没法另开副本。两只会改到同一批文件。",
    "budding.why.sandbox": "同一个文件夹：沙箱把它留在这里。两只会改到同一批文件。",
    "budding.why.limited":
      "同一个文件夹：这个账号不能运行程序，没法另开副本。两只会改到同一批文件。",
    "budding.task": "对新的那只说",
    "budding.word": "对 {name} 说",
    "budding.optional": "可以不填",
    "budding.wires": "它收听 {name} 收听的频道。交接线留在 {name} 那边，免得同一个结果送两次。",
    "budding.cannot.outside": "{name} 在 KT 外面运行：它的聊天记录不在这里，所以不能分化。",
    "budding.cannot.program":
      "{name} 由另一个程序运行，聊天记录存在那个程序里。KT 只能复制一半，所以不能分化。",
    "budding.cannot.unsaved": "{name} 没有保存对话记录，没有可以共享的过去。",
    "budding.cannot.older":
      "{name} 那台机器上的 KohakuTerrarium 版本太旧，还不支持分化，请在那边更新。",
    "budding.made": "{name} 来了",
    "budding.worksIn": "它在自己的副本里工作，分支 {branch}。",
    "budding.left":
      "Git 还没跟踪、又太大而没复制过去的新文件：{count} 个。它们只在原来的文件夹里。",
    "budding.giveBack": "收回到 {of}",
    "budding.givesBack": "{name} 会写下 {of} 该知道的，然后离开",
    "budding.copyStays": "{name} 留下了改动",
    "budding.copyWhere": "这些改动还没有全部进项目，留在 {folder}，分支 {branch}。",
    "budding.cameOutOf": "分化自 {name}",
    "graph.layer.buds": "分化",
    "graph.line.bud": "{target} 分化自 {source}，知道它的过去",
    "graph.edge.kind.bud": "分化自",
    "graph.edge.explain.bud": "目标是从来源分化出来的，有同样的过去。这条线不传送任何东西。",
  },
  ja: {
    "chat.fileNote.beganAsBud":
      "ここからは {of} から分かれたクリーチャーです。上の会話は {of} とのものです。",
    "chat.fileNote.budWorksIn": "{folder} で作業しています（ブランチ {branch}）。",
    "budding.menu": "2 つに分ける…",
    "budding.fromHere":
      "{name} がここから 2 つに分かれる：新しい方はこの返答までのすべてを知っています",
    "budding.title": "{name} が 2 つに分かれる",
    "budding.make": "2 つに分ける",
    "budding.name": "新しい方の名前",
    "budding.knows": "知っていること",
    "budding.everything": "今までのすべて。設定とメモも同じです",
    "budding.upTo": "この返答までのすべて：「{answer}」",
    "budding.upToHere": "この返答までのすべて",
    "budding.folder": "作業場所",
    "budding.folder.own": "自分用のコピー",
    "budding.folder.same": "同じフォルダー",
    "budding.folder.ownMeans":
      "自分の Git ブランチで作業します。コミットしていない変更も持っていき、成果はあなたに確認したうえでマージで戻ります。",
    "budding.folder.sameMeans": "どちらも同じファイルを変更します。",
    "budding.why.not_a_repository":
      "同じフォルダー：Git プロジェクトではないのでコピーはありません。どちらも同じファイルを変更します。",
    "budding.why.no_git":
      "同じフォルダー：Git がインストールされていないのでコピーはありません。どちらも同じファイルを変更します。",
    "budding.why.no_commit":
      "同じフォルダー：まだコミットがないのでコピーはありません。どちらも同じファイルを変更します。",
    "budding.why.sandbox":
      "同じフォルダー：サンドボックスでここに限られています。どちらも同じファイルを変更します。",
    "budding.why.limited":
      "同じフォルダー：このアカウントはプログラムを起動できないのでコピーはありません。どちらも同じファイルを変更します。",
    "budding.task": "新しい方へ",
    "budding.word": "{name} へ",
    "budding.optional": "空のままでもかまいません",
    "budding.wires":
      "{name} が聞くチャンネルを聞きます。結果が二重に届かないよう、回答の引き渡しは {name} に残ります。",
    "budding.cannot.outside":
      "{name} は KT の外で動いています。会話がここにないので、2 つに分けられません。",
    "budding.cannot.program":
      "{name} は別のプログラムが動かしていて、会話もその中にあります。KT には半分しか写せないので、2 つに分けられません。",
    "budding.cannot.unsaved":
      "{name} はセッションに保存されていないので、共有できる過去がありません。",
    "budding.cannot.older":
      "{name} のマシンの KohakuTerrarium は古く、まだできません。そちらで更新してください。",
    "budding.made": "{name} が生まれました",
    "budding.worksIn": "自分用のコピーで作業します（ブランチ {branch}）。",
    "budding.left":
      "Git がまだ知らず、大きすぎてコピーしなかった新しいファイル：{count} 個。元のフォルダーにだけあります。",
    "budding.giveBack": "{of} に戻す",
    "budding.givesBack": "{name} は {of} が知っておくべきことを書いてから去ります",
    "budding.copyStays": "{name} の変更が残っています",
    "budding.copyWhere":
      "まだ全部はプロジェクトに入っていません。{folder} のブランチ {branch} に残っています。",
    "budding.cameOutOf": "{name} から分かれた",
    "graph.layer.buds": "分かれた元",
    "graph.line.bud": "{target} は {source} から分かれ、その過去を知っています",
    "graph.edge.kind.bud": "分かれた元",
    "graph.edge.explain.bud":
      "リンク先はリンク元から分かれ、同じ過去を持っています。このリンクでは何も送られません。",
  },
  ko: {
    "chat.fileNote.beganAsBud":
      "여기부터는 {of}에서 나뉜 크리처입니다. 위의 대화는 {of}와 나눈 것입니다.",
    "chat.fileNote.budWorksIn": "{folder}에서 작업합니다(브랜치 {branch}).",
    "budding.menu": "둘로 나누기…",
    "budding.fromHere": "여기서 {name} 둘로 나누기: 새 크리처는 이 답까지의 모든 것을 압니다",
    "budding.title": "{name} 둘로 나누기",
    "budding.make": "둘로 나누기",
    "budding.name": "새 크리처의 이름",
    "budding.knows": "아는 것",
    "budding.everything": "지금까지의 모든 것, 설정과 메모도 같습니다",
    "budding.upTo": "이 답까지의 모든 것: “{answer}”",
    "budding.upToHere": "이 답까지의 모든 것",
    "budding.folder": "작업 위치",
    "budding.folder.own": "자기 사본",
    "budding.folder.same": "같은 폴더",
    "budding.folder.ownMeans":
      "자기 Git 브랜치에서 작업합니다. 커밋하지 않은 것도 가져가며, 결과는 확인을 받은 뒤 병합으로 돌아옵니다.",
    "budding.folder.sameMeans": "둘 다 같은 파일을 바꿉니다.",
    "budding.why.not_a_repository":
      "같은 폴더: Git 프로젝트가 아니라서 사본이 없습니다. 둘 다 같은 파일을 바꿉니다.",
    "budding.why.no_git":
      "같은 폴더: Git이 설치되어 있지 않아 사본이 없습니다. 둘 다 같은 파일을 바꿉니다.",
    "budding.why.no_commit":
      "같은 폴더: 아직 커밋이 없어서 사본이 없습니다. 둘 다 같은 파일을 바꿉니다.",
    "budding.why.sandbox":
      "같은 폴더: 샌드박스 때문에 여기에만 머뭅니다. 둘 다 같은 파일을 바꿉니다.",
    "budding.why.limited":
      "같은 폴더: 이 계정은 프로그램을 실행할 수 없어 사본이 없습니다. 둘 다 같은 파일을 바꿉니다.",
    "budding.task": "새 크리처에게",
    "budding.word": "{name}에게",
    "budding.optional": "비워 두어도 됩니다",
    "budding.wires":
      "{name}이(가) 듣는 채널을 듣습니다. 결과가 두 번 가지 않도록 답 넘기기는 {name}에 남습니다.",
    "budding.cannot.outside":
      "{name}은(는) KT 밖에서 실행됩니다. 대화가 여기에 없어서 둘로 나눌 수 없습니다.",
    "budding.cannot.program":
      "{name}은(는) 다른 프로그램이 실행하며 대화도 그 안에 있습니다. KT는 절반만 복사할 수 있어서 둘로 나눌 수 없습니다.",
    "budding.cannot.unsaved": "{name}은(는) 세션에 저장되지 않아 나눌 과거가 없습니다.",
    "budding.cannot.older":
      "{name}이(가) 있는 컴퓨터의 KohakuTerrarium이 오래되어 아직 할 수 없습니다. 그쪽에서 업데이트하세요.",
    "budding.made": "{name}이(가) 생겼습니다",
    "budding.worksIn": "자기 사본에서 작업합니다(브랜치 {branch}).",
    "budding.left":
      "Git이 아직 모르고 너무 커서 복사하지 않은 새 파일: {count}개. 원래 폴더에만 있습니다.",
    "budding.giveBack": "{of}에게 돌려주기",
    "budding.givesBack": "{name}이(가) {of}이(가) 알아야 할 것을 적은 뒤 떠납니다",
    "budding.copyStays": "{name}의 변경이 남아 있습니다",
    "budding.copyWhere":
      "아직 모두 프로젝트에 들어가지 않았습니다. {folder}의 브랜치 {branch}에 남아 있습니다.",
    "budding.cameOutOf": "{name}에서 나뉨",
    "graph.layer.buds": "나뉜 관계",
    "graph.line.bud": "{target}은(는) {source}에서 나뉘었고 그 과거를 압니다",
    "graph.edge.kind.bud": "나뉜 원본",
    "graph.edge.explain.bud":
      "대상은 출발 크리처에서 나뉘었고 같은 과거를 가집니다. 이 선으로는 아무것도 보내지 않습니다.",
  },
  de: {
    "chat.fileNote.beganAsBud":
      "Ab hier ist das eine Kreatur, die von {of} stammt. Was darüber steht, wurde mit {of} gesprochen.",
    "chat.fileNote.budWorksIn": "Sie arbeitet in {folder}, auf dem Branch {branch}.",
    "budding.menu": "Zu zweien werden…",
    "budding.fromHere":
      "{name} wird ab hier zu zweien: die zweite weiß alles bis zu dieser Antwort",
    "budding.title": "{name} wird zu zweien",
    "budding.make": "Zu zweien werden",
    "budding.name": "Name der neuen",
    "budding.knows": "Sie weiß",
    "budding.everything": "Alles bis jetzt, mit denselben Einstellungen und Notizen",
    "budding.upTo": "Alles bis zu dieser Antwort: „{answer}“",
    "budding.upToHere": "Alles bis zu dieser Antwort",
    "budding.folder": "Sie arbeitet",
    "budding.folder.own": "in einer eigenen Kopie",
    "budding.folder.same": "im selben Ordner",
    "budding.folder.ownMeans":
      "Auf einem eigenen Git-Branch. Was nicht committet ist, kommt mit; ihre Arbeit kommt durch einen Merge zurück, nach dem du gefragt wirst.",
    "budding.folder.sameMeans": "Beide ändern dieselben Dateien.",
    "budding.why.not_a_repository":
      "Im selben Ordner: Er ist kein Git-Projekt, also gibt es keine Kopie. Beide ändern dieselben Dateien.",
    "budding.why.no_git":
      "Im selben Ordner: Git ist nicht installiert, also gibt es keine Kopie. Beide ändern dieselben Dateien.",
    "budding.why.no_commit":
      "Im selben Ordner: Noch ist nichts committet, also gibt es keine Kopie. Beide ändern dieselben Dateien.",
    "budding.why.sandbox":
      "Im selben Ordner: Ihre Sandbox hält sie dort. Beide ändern dieselben Dateien.",
    "budding.why.limited":
      "Im selben Ordner: Dieses Konto startet keine Programme, also gibt es keine Kopie. Beide ändern dieselben Dateien.",
    "budding.task": "An die neue",
    "budding.word": "An {name}",
    "budding.optional": "darf leer bleiben",
    "budding.wires":
      "Sie hört die Kanäle, die {name} hört. Die Übergaben bleiben bei {name}, damit kein Ergebnis zweimal ankommt.",
    "budding.cannot.outside":
      "{name} läuft außerhalb von KT: Das Gespräch liegt nicht hier, deshalb geht es nicht.",
    "budding.cannot.program":
      "{name} wird von einem anderen Programm ausgeführt, das das Gespräch selbst aufbewahrt. KT könnte nur die Hälfte kopieren, deshalb geht es nicht.",
    "budding.cannot.unsaved":
      "{name} ist in keiner Sitzung gespeichert, also gibt es keine gemeinsame Vergangenheit.",
    "budding.cannot.older":
      "Das KohakuTerrarium auf dem Rechner von {name} ist älter und kann das nicht: dort aktualisieren.",
    "budding.made": "{name} ist jetzt da",
    "budding.worksIn": "Sie arbeitet in einer eigenen Kopie, auf dem Branch {branch}.",
    "budding.left":
      "Neue Dateien, die Git noch nicht kennt und die zu groß zum Kopieren sind: {count}. Sie liegen nur im ersten Ordner.",
    "budding.giveBack": "An {of} zurückgeben",
    "budding.givesBack": "{name} schreibt auf, was {of} wissen sollte, und geht dann",
    "budding.copyStays": "{name} hat Änderungen hinterlassen",
    "budding.copyWhere":
      "Sie sind noch nicht alle im Projekt: Sie bleiben in {folder}, auf dem Branch {branch}.",
    "budding.cameOutOf": "Stammt von {name}",
    "graph.layer.buds": "Wer aus wem hervorging",
    "graph.line.bud": "{target} stammt von {source} und kennt ihre Vergangenheit",
    "graph.edge.kind.bud": "Stammt von",
    "graph.edge.explain.bud":
      "Das Ziel stammt von der Quelle und hat dieselbe Vergangenheit. Über diese Linie wird nichts gesendet.",
  },
}
