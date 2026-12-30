// Words for what the server names itself: drive kinds and the starters
// of the Studio. English has none here, because the server's own words are English.
export default {
  en: {},
  "zh-TW": {
    "settings.drive.registration.generic.description": "照你寫的內容去做，生物回報做完就結束。",
    "settings.drive.registration.goal.description": "讓生物一直朝一個目標努力，直到達成。",
    "studio.starters.creatures.blank.label": "只聊天",
    "studio.starters.creatures.blank.summary":
      "不帶工具的生物。幫它設定性格和用途，之後再加入模組。",
    "studio.starters.creatures.coder.label": "在資料夾裡工作",
    "studio.starters.creatures.coder.summary":
      "在工作資料夾裡讀、改、執行檔案，還帶一個負責探索的小幫手。",
    "studio.starters.creatures.researcher.label": "上網研究",
    "studio.starters.creatures.researcher.summary": "搜尋並閱讀網頁，然後寫出附帶來源的研究結果。",
    "studio.starters.inputs.blank.label": "逐行讀取檔案",
    "studio.starters.inputs.blank.summary":
      "檔案每附加一行，就作為一則訊息發給生物；在選項裡設定 path。",
    "studio.starters.outputs.blank.label": "附加到檔案",
    "studio.starters.outputs.blank.summary": "把生物說的話寫進檔案，每輪一段；在選項裡設定 path。",
    "studio.starters.outputs.webhook.label": "傳送到 Webhook",
    "studio.starters.outputs.webhook.summary":
      "把生物說的話以 JSON 傳送到一個 URL；在選項裡設定 url。",
    "studio.starters.plugins.blank.label": "監視工具呼叫",
    "studio.starters.plugins.blank.summary":
      "在每次工具呼叫前後執行；這個範例會記錄每次呼叫與結果的長度。",
    "studio.starters.plugins.llm_note.label": "附加到每次模型呼叫",
    "studio.starters.plugins.llm_note.summary":
      "在每次模型呼叫前執行；這個範例會附加一段模型每輪都會讀到的備註。",
    "studio.starters.plugins.tool_guard.label": "攔截部分工具",
    "studio.starters.plugins.tool_guard.summary":
      "在工具呼叫執行前攔下它；模型會把攔截原因當作工具結果收到。",
    "studio.starters.subagents.blank.label": "查資料",
    "studio.starters.subagents.blank.summary":
      "生物把問題交給這個助手；它只讀和搜尋，不改任何東西。",
    "studio.starters.subagents.editor.label": "做修改",
    "studio.starters.subagents.editor.summary": "生物把任務交給這個助手，它可以讀和改檔案。",
    "studio.starters.tools.blank.label": "回傳一個值",
    "studio.starters.tools.blank.summary":
      "模型帶參數呼叫它，拿回一段文字。修改函式本體來實作具體功能。",
    "studio.starters.tools.long_job.label": "長時間的工作",
    "studio.starters.tools.long_job.summary": "在背景執行；生物繼續工作，任務結束時會收到通知。",
    "studio.starters.tools.web_api.label": "呼叫 Web API",
    "studio.starters.tools.web_api.summary": "透過 HTTP 請求一個 URL，把回應內容交給模型。",
    "studio.starters.tools.workspace_file.label": "操作工作區",
    "studio.starters.tools.workspace_file.summary":
      "拿到生物的 context，路徑照它的工作資料夾解析。",
    "studio.starters.triggers.blank.label": "定時喚醒",
    "studio.starters.triggers.blank.summary":
      "每隔幾秒用它的提示詞喚醒生物；在選項裡設定 interval。",
    "studio.starters.triggers.file_change.label": "檔案變更時喚醒",
    "studio.starters.triggers.file_change.summary":
      "一直檢查一個檔案，被改到就叫醒生物；在選項裡設定 path。",
  },
  "zh-CN": {
    "settings.drive.registration.generic.description": "按你写的内容去做，生物报告做完就结束。",
    "settings.drive.registration.goal.description": "让生物一直朝一个目标努力，直到达成。",
    "studio.starters.creatures.blank.label": "只聊天",
    "studio.starters.creatures.blank.summary": "不带工具的生物。给它设定性格和用途，之后再加模块。",
    "studio.starters.creatures.coder.label": "在文件夹里干活",
    "studio.starters.creatures.coder.summary":
      "在工作目录里读取、编辑和运行文件，还带一个负责摸清代码的助手。",
    "studio.starters.creatures.researcher.label": "上网调研",
    "studio.starters.creatures.researcher.summary": "搜索并阅读网页，然后写出带来源的调研结果。",
    "studio.starters.inputs.blank.label": "逐行读取文件",
    "studio.starters.inputs.blank.summary":
      "文件每追加一行，就作为一条消息发给生物；在选项里设置 path。",
    "studio.starters.outputs.blank.label": "追加到文件",
    "studio.starters.outputs.blank.summary": "把生物说的话写进文件，每轮一段；在选项里设置 path。",
    "studio.starters.outputs.webhook.label": "发送到 Webhook",
    "studio.starters.outputs.webhook.summary":
      "把生物说的话以 JSON 发送到一个 URL；在选项里设置 url。",
    "studio.starters.plugins.blank.label": "监视工具调用",
    "studio.starters.plugins.blank.summary":
      "在每次工具调用前后运行；这个示例记录每次调用和结果的长度。",
    "studio.starters.plugins.llm_note.label": "附加到每次模型调用",
    "studio.starters.plugins.llm_note.summary":
      "在每次模型调用前运行；这个示例追加一段模型每轮都会读到的备注。",
    "studio.starters.plugins.tool_guard.label": "拦截部分工具",
    "studio.starters.plugins.tool_guard.summary":
      "在工具调用执行前拦下它；模型会把拦截原因当作工具结果收到。",
    "studio.starters.subagents.blank.label": "查资料",
    "studio.starters.subagents.blank.summary": "生物把问题交给这个助手；它只读取和搜索，从不修改。",
    "studio.starters.subagents.editor.label": "做修改",
    "studio.starters.subagents.editor.summary": "生物把任务交给这个助手；它可以读取和编辑文件。",
    "studio.starters.tools.blank.label": "返回一个值",
    "studio.starters.tools.blank.summary":
      "模型带参数调用它，拿回一段文本。修改函数体来实现具体功能。",
    "studio.starters.tools.long_job.label": "运行长任务",
    "studio.starters.tools.long_job.summary": "在后台运行；生物继续工作，任务结束时会收到通知。",
    "studio.starters.tools.web_api.label": "调用 Web API",
    "studio.starters.tools.web_api.summary": "通过 HTTP 请求一个 URL，把返回内容交给模型。",
    "studio.starters.tools.workspace_file.label": "操作工作区",
    "studio.starters.tools.workspace_file.summary":
      "获取生物的运行上下文，按它的工作目录解析文件路径。",
    "studio.starters.triggers.blank.label": "定时唤醒",
    "studio.starters.triggers.blank.summary":
      "每隔几秒用它的提示词唤醒生物；在选项里设置 interval。",
    "studio.starters.triggers.file_change.label": "文件变化时唤醒",
    "studio.starters.triggers.file_change.summary":
      "持续监测指定文件，文件有改动时唤醒生物；在选项里设置 path。",
  },
  ja: {
    "settings.drive.registration.generic.description":
      "書かれた内容のとおりに進め、クリーチャーが終わったと報告すると終了します。",
    "settings.drive.registration.goal.description": "ひとつの目標を、達成するまで追い続けます。",
    "studio.starters.creatures.blank.label": "会話だけ",
    "studio.starters.creatures.blank.summary":
      "ツールなしのクリーチャー。性格と目的を決めて、モジュールは後から追加できます。",
    "studio.starters.creatures.coder.label": "フォルダーで作業",
    "studio.starters.creatures.coder.summary":
      "作業フォルダーのファイルを読み、編集し、実行します。探索役のヘルパー付き。",
    "studio.starters.creatures.researcher.label": "ウェブで調査",
    "studio.starters.creatures.researcher.summary":
      "ウェブページを検索して読み、出典付きで調査結果をまとめます。",
    "studio.starters.inputs.blank.label": "ファイルから行を読む",
    "studio.starters.inputs.blank.summary":
      "ファイルに 1 行追加されるたびに、メッセージとしてクリーチャーに送ります。オプションで path を指定します。",
    "studio.starters.outputs.blank.label": "ファイルに追記",
    "studio.starters.outputs.blank.summary":
      "クリーチャーの発言をターンごとにファイルへ書き出します。オプションで path を指定します。",
    "studio.starters.outputs.webhook.label": "Webhook に送信",
    "studio.starters.outputs.webhook.summary":
      "クリーチャーの発言を JSON で URL に送ります。オプションで url を指定します。",
    "studio.starters.plugins.blank.label": "ツール呼び出しを監視",
    "studio.starters.plugins.blank.summary":
      "ツール呼び出しの前後に実行されます。この例は各呼び出しと結果の長さを記録します。",
    "studio.starters.plugins.llm_note.label": "モデル呼び出しごとに追記",
    "studio.starters.plugins.llm_note.summary":
      "モデル呼び出しの前に実行されます。この例は、モデルが毎ターン読むメモを追加します。",
    "studio.starters.plugins.tool_guard.label": "一部のツールを止める",
    "studio.starters.plugins.tool_guard.summary":
      "ツール呼び出しを実行前に止めます。モデルは理由をツールの結果として受け取ります。",
    "studio.starters.subagents.blank.label": "調べもの",
    "studio.starters.subagents.blank.summary":
      "クリーチャーが質問を任せるヘルパー。読み取りと検索だけで、変更はしません。",
    "studio.starters.subagents.editor.label": "変更を加える",
    "studio.starters.subagents.editor.summary":
      "クリーチャーが作業を任せるヘルパー。ファイルの読み取りと編集ができます。",
    "studio.starters.tools.blank.label": "値を返す",
    "studio.starters.tools.blank.summary":
      "モデルが引数付きで呼び出し、テキストを受け取ります。関数の本体を書き換えて使います。",
    "studio.starters.tools.long_job.label": "時間のかかる処理を実行",
    "studio.starters.tools.long_job.summary":
      "バックグラウンドで実行します。クリーチャーは作業を続け、終わると通知を受けます。",
    "studio.starters.tools.web_api.label": "Web API を呼び出す",
    "studio.starters.tools.web_api.summary":
      "URL に HTTP リクエストを送り、応答の内容をモデルに渡します。",
    "studio.starters.tools.workspace_file.label": "作業フォルダーで動く",
    "studio.starters.tools.workspace_file.summary":
      "クリーチャーのコンテキストを受け取り、パスはその作業フォルダーを基準に解決します。",
    "studio.starters.triggers.blank.label": "定期的に起こす",
    "studio.starters.triggers.blank.summary":
      "数秒ごとに、指定したプロンプトでクリーチャーを起こします。オプションで interval を指定します。",
    "studio.starters.triggers.file_change.label": "ファイルの変更で起こす",
    "studio.starters.triggers.file_change.summary":
      "ファイルを監視し、変更されるとクリーチャーを起こします。オプションで path を指定します。",
  },
  de: {
    "settings.drive.registration.generic.description":
      "Folgt dem, was du hineinschreibst, und endet, wenn die Kreatur es als erledigt meldet.",
    "settings.drive.registration.goal.description": "Verfolgt ein Ziel, bis es erreicht ist.",
    "studio.starters.creatures.blank.label": "Nur chatten",
    "studio.starters.creatures.blank.summary":
      "Eine Kreatur ohne Werkzeuge. Gib ihr Charakter und Zweck; Module kommen später dazu.",
    "studio.starters.creatures.coder.label": "In einem Ordner arbeiten",
    "studio.starters.creatures.coder.summary":
      "Liest, bearbeitet und startet Dateien im Arbeitsordner, mit einem Helfer zum Erkunden.",
    "studio.starters.creatures.researcher.label": "Im Web recherchieren",
    "studio.starters.creatures.researcher.summary":
      "Sucht und liest Webseiten und schreibt die Ergebnisse mit Quellen auf.",
    "studio.starters.inputs.blank.label": "Zeilen aus einer Datei lesen",
    "studio.starters.inputs.blank.summary":
      "Jede neue Zeile der Datei geht als Nachricht an die Kreatur; lege path in den Optionen fest.",
    "studio.starters.outputs.blank.label": "An eine Datei anhängen",
    "studio.starters.outputs.blank.summary":
      "Schreibt in eine Datei, was die Kreatur sagt, ein Absatz je Runde; lege path in den Optionen fest.",
    "studio.starters.outputs.webhook.label": "An einen Webhook senden",
    "studio.starters.outputs.webhook.summary":
      "Sendet als JSON an eine URL, was die Kreatur sagt; lege url in den Optionen fest.",
    "studio.starters.plugins.blank.label": "Werkzeugaufrufe beobachten",
    "studio.starters.plugins.blank.summary":
      "Läuft vor und nach jedem Werkzeugaufruf; das Beispiel protokolliert Aufruf und Länge des Ergebnisses.",
    "studio.starters.plugins.llm_note.label": "Jeden Modellaufruf ergänzen",
    "studio.starters.plugins.llm_note.summary":
      "Läuft vor jedem Modellaufruf; das Beispiel hängt eine Notiz an, die das Modell in jeder Runde liest.",
    "studio.starters.plugins.tool_guard.label": "Einige Werkzeuge sperren",
    "studio.starters.plugins.tool_guard.summary":
      "Hält einen Werkzeugaufruf an, bevor er läuft; das Modell bekommt den Grund als Ergebnis.",
    "studio.starters.subagents.blank.label": "Etwas nachschlagen",
    "studio.starters.subagents.blank.summary":
      "Die Kreatur gibt diesem Helfer eine Frage; er liest und sucht nur und ändert nie etwas.",
    "studio.starters.subagents.editor.label": "Änderungen machen",
    "studio.starters.subagents.editor.summary":
      "Die Kreatur gibt diesem Helfer eine Aufgabe; er kann Dateien lesen und bearbeiten.",
    "studio.starters.tools.blank.label": "Einen Wert zurückgeben",
    "studio.starters.tools.blank.summary":
      "Das Modell ruft es mit Argumenten auf und bekommt Text zurück. Ändere den Funktionsrumpf für deine Aufgabe.",
    "studio.starters.tools.long_job.label": "Eine lange Aufgabe ausführen",
    "studio.starters.tools.long_job.summary":
      "Läuft im Hintergrund; die Kreatur arbeitet weiter und erfährt, wenn es fertig ist.",
    "studio.starters.tools.web_api.label": "Eine Web-API aufrufen",
    "studio.starters.tools.web_api.summary":
      "Fragt eine URL per HTTP ab und gibt dem Modell den Inhalt der Antwort.",
    "studio.starters.tools.workspace_file.label": "Im Arbeitsordner arbeiten",
    "studio.starters.tools.workspace_file.summary":
      "Bekommt den Kontext der Kreatur; Pfade gelten ab ihrem Arbeitsordner.",
    "studio.starters.triggers.blank.label": "Regelmäßig wecken",
    "studio.starters.triggers.blank.summary":
      "Weckt die Kreatur alle paar Sekunden mit seinem Prompt; lege interval in den Optionen fest.",
    "studio.starters.triggers.file_change.label": "Bei Dateiänderung wecken",
    "studio.starters.triggers.file_change.summary":
      "Prüft eine Datei und weckt die Kreatur, wenn sie sich ändert; lege path in den Optionen fest.",
  },
  ko: {
    "settings.drive.registration.generic.description":
      "적어 준 내용대로 진행하고, 크리처가 끝났다고 알리면 종료됩니다.",
    "settings.drive.registration.goal.description": "하나의 목표를 이룰 때까지 계속 추진합니다.",
    "studio.starters.creatures.blank.label": "대화만",
    "studio.starters.creatures.blank.summary":
      "도구가 없는 크리처입니다. 성격과 목적을 정하고 모듈은 나중에 추가하세요.",
    "studio.starters.creatures.coder.label": "폴더에서 작업",
    "studio.starters.creatures.coder.summary":
      "작업 폴더의 파일을 읽고 편집하고 실행하며, 탐색용 도우미가 있습니다.",
    "studio.starters.creatures.researcher.label": "웹 조사",
    "studio.starters.creatures.researcher.summary":
      "웹 페이지를 검색해 읽고 출처와 함께 조사 결과를 작성합니다.",
    "studio.starters.inputs.blank.label": "파일에서 줄 읽기",
    "studio.starters.inputs.blank.summary":
      "파일에 줄이 추가될 때마다 크리처에게 메시지로 보냅니다. 옵션에서 path를 설정하세요.",
    "studio.starters.outputs.blank.label": "파일에 추가",
    "studio.starters.outputs.blank.summary":
      "크리처의 말을 턴마다 한 단락씩 파일에 씁니다. 옵션에서 path를 설정하세요.",
    "studio.starters.outputs.webhook.label": "웹훅으로 보내기",
    "studio.starters.outputs.webhook.summary":
      "크리처의 말을 JSON으로 URL에 보냅니다. 옵션에서 url을 설정하세요.",
    "studio.starters.plugins.blank.label": "도구 호출 지켜보기",
    "studio.starters.plugins.blank.summary":
      "도구 호출 전후에 실행됩니다. 이 예제는 각 호출과 결과의 길이를 기록합니다.",
    "studio.starters.plugins.llm_note.label": "모델 호출마다 덧붙이기",
    "studio.starters.plugins.llm_note.summary":
      "모델 호출 전에 실행됩니다. 이 예제는 모델이 매 턴 읽는 메모를 덧붙입니다.",
    "studio.starters.plugins.tool_guard.label": "일부 도구 막기",
    "studio.starters.plugins.tool_guard.summary":
      "도구 호출을 실행 전에 막습니다. 모델은 그 이유를 도구 결과로 받습니다.",
    "studio.starters.subagents.blank.label": "자료 찾기",
    "studio.starters.subagents.blank.summary":
      "크리처가 질문을 맡기는 도우미입니다. 읽고 검색만 하며 바꾸지 않습니다.",
    "studio.starters.subagents.editor.label": "변경하기",
    "studio.starters.subagents.editor.summary":
      "크리처가 작업을 맡기는 도우미입니다. 파일을 읽고 편집할 수 있습니다.",
    "studio.starters.tools.blank.label": "값 반환",
    "studio.starters.tools.blank.summary":
      "모델이 인수와 함께 호출하고 텍스트를 돌려받습니다. 함수 본문을 바꿔 기능을 만드세요.",
    "studio.starters.tools.long_job.label": "오래 걸리는 작업 실행",
    "studio.starters.tools.long_job.summary":
      "백그라운드에서 실행됩니다. 크리처는 계속 일하고 끝나면 알림을 받습니다.",
    "studio.starters.tools.web_api.label": "웹 API 호출",
    "studio.starters.tools.web_api.summary": "URL에 HTTP로 요청하고 응답 내용을 모델에 전달합니다.",
    "studio.starters.tools.workspace_file.label": "작업 공간 다루기",
    "studio.starters.tools.workspace_file.summary":
      "크리처의 컨텍스트를 받아 작업 폴더를 기준으로 경로를 해석합니다.",
    "studio.starters.triggers.blank.label": "주기적으로 깨우기",
    "studio.starters.triggers.blank.summary":
      "몇 초마다 해당 프롬프트로 크리처를 깨웁니다. 옵션에서 interval을 설정하세요.",
    "studio.starters.triggers.file_change.label": "파일이 바뀌면 깨우기",
    "studio.starters.triggers.file_change.summary":
      "파일을 확인하다가 바뀌면 크리처를 깨웁니다. 옵션에서 path를 설정하세요.",
  },
}
