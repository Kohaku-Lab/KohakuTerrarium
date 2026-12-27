// Texts about adding and testing MCP servers, for Settings and Studio.
export default {
  en: {
    "settings.mcp.ofOneHint":
      "Servers with tools for this creature. A switch here is for this creature only; it stays with the conversation.",
    "settings.mcp.ofOneNone": "It has no MCP server yet.",
    "settings.mcp.waiting": "Connects with the next message",
    "settings.mcp.again": "Try again",
    "settings.mcp.addForOne": "Add for this creature only",
    "settings.mcp.whose.everyone": "for every creature",
    "settings.mcp.whose.config": "from its config",
    "settings.mcp.whose.session": "only this one",
    "settings.mcp.connected": ({ n }) => `Connected · ${n} tool${n === 1 ? "" : "s"}`,
    "settings.mcp.paste":
      "Paste what the server's README gives: the JSON for Claude or Cursor, a command, or an address.",
    "settings.mcp.addPasted": "Add",
    "settings.mcp.blanks": "The README leaves these to you. An empty one stays as it is written.",
    "settings.mcp.replaces": "Already there and replaced: {names}",
    "settings.mcp.byFields": "Or fill in the fields",
    "settings.mcp.try": "Test",
    "settings.mcp.starting":
      "Starting. The first start may download it, which can take a few minutes.",
    "settings.mcp.connecting": "Connecting…",
    "settings.mcp.cwd": "Folder",
    "settings.mcp.cwdHint":
      "Where the program runs. Empty: the working folder of the creature that uses it.",
    "settings.mcp.connectTimeoutHint":
      "How many seconds it may take to answer. If empty, a turn waits 20 seconds and then goes on; the tools appear once it answers.",
  },
  "zh-TW": {
    "settings.mcp.ofOneHint": "給這隻生物工具的伺服器。這裡的開關只管這一隻，會跟著對話一起存。",
    "settings.mcp.ofOneNone": "它還沒有 MCP 伺服器。",
    "settings.mcp.waiting": "下一則訊息時連線",
    "settings.mcp.again": "再試一次",
    "settings.mcp.addForOne": "只給這隻生物加一個",
    "settings.mcp.whose.everyone": "所有生物都有",
    "settings.mcp.whose.config": "寫在它的設定檔裡",
    "settings.mcp.whose.session": "只有這一隻",
    "settings.mcp.connected": "已連線 · {n} 個工具",
    "settings.mcp.paste":
      "貼上伺服器的 README 給的內容：給 Claude 或 Cursor 的 JSON、一行指令，或一個網址。",
    "settings.mcp.addPasted": "新增",
    "settings.mcp.blanks": "README 把這些留給你填。空著的就照它寫的。",
    "settings.mcp.replaces": "已經有了，會被取代：{names}",
    "settings.mcp.byFields": "或自己填欄位",
    "settings.mcp.try": "測試",
    "settings.mcp.starting": "正在啟動。第一次啟動時可能要先下載，會花幾分鐘。",
    "settings.mcp.connecting": "連線中…",
    "settings.mcp.cwd": "資料夾",
    "settings.mcp.cwdHint": "程式在哪裡執行。空著：使用它的生物的工作資料夾。",
    "settings.mcp.connectTimeoutHint":
      "最多等它回應幾秒。空著：一輪先等 20 秒就繼續，等它回應後工具才會出現。",
  },
  "zh-CN": {
    "settings.mcp.ofOneHint":
      "给这只生物提供工具的服务器。这里的开关只管这一只，会随对话一起保存。",
    "settings.mcp.ofOneNone": "它还没有 MCP 服务器。",
    "settings.mcp.waiting": "下一条消息时连接",
    "settings.mcp.again": "再试一次",
    "settings.mcp.addForOne": "只给这只生物加一个",
    "settings.mcp.whose.everyone": "所有生物都有",
    "settings.mcp.whose.config": "写在它的配置文件里",
    "settings.mcp.whose.session": "只有这一只",
    "settings.mcp.connected": "已连接 · {n} 个工具",
    "settings.mcp.paste":
      "粘贴服务器的 README 给的内容：给 Claude 或 Cursor 的 JSON、一行命令，或一个地址。",
    "settings.mcp.addPasted": "添加",
    "settings.mcp.blanks": "README 把这些留给你填。留空的就照它写的。",
    "settings.mcp.replaces": "已经有了，会被替换：{names}",
    "settings.mcp.byFields": "或自己填字段",
    "settings.mcp.try": "测试",
    "settings.mcp.starting": "正在启动。第一次启动时可能要先下载，会花几分钟。",
    "settings.mcp.connecting": "连接中…",
    "settings.mcp.cwd": "运行目录",
    "settings.mcp.cwdHint": "程序在哪个目录里运行。留空：使用它的生物的工作目录。",
    "settings.mcp.connectTimeoutHint":
      "最多等它响应几秒。留空：一轮先等 20 秒就继续，等它响应后工具才会出现。",
  },
  ja: {
    "settings.mcp.ofOneHint":
      "このクリーチャーにツールを渡すサーバーです。ここのスイッチはこのクリーチャーだけに効き、会話と一緒に保存されます。",
    "settings.mcp.ofOneNone": "MCP サーバーはまだありません。",
    "settings.mcp.waiting": "次のメッセージで接続します",
    "settings.mcp.again": "もう一度試す",
    "settings.mcp.addForOne": "このクリーチャーだけに追加",
    "settings.mcp.whose.everyone": "すべてのクリーチャー",
    "settings.mcp.whose.config": "設定ファイルから",
    "settings.mcp.whose.session": "このクリーチャーだけ",
    "settings.mcp.connected": "接続済み · ツール {n} 個",
    "settings.mcp.paste":
      "サーバーの README にある内容を貼り付けてください。Claude や Cursor 用の JSON、コマンド、アドレスのどれでもかまいません。",
    "settings.mcp.addPasted": "追加",
    "settings.mcp.blanks":
      "README で空けてある部分です。何も入れないと、書いてあるとおりになります。",
    "settings.mcp.replaces": "すでにあるので置き換えます：{names}",
    "settings.mcp.byFields": "または項目を入力",
    "settings.mcp.try": "テスト",
    "settings.mcp.starting": "起動しています。初回はダウンロードのため数分かかることがあります。",
    "settings.mcp.connecting": "接続中…",
    "settings.mcp.cwd": "フォルダー",
    "settings.mcp.cwdHint":
      "プログラムを実行する場所。空なら、使うクリーチャーの作業フォルダーです。",
    "settings.mcp.connectTimeoutHint":
      "応答を待つ秒数。空なら、ターンは 20 秒待って先に進み、応答があった時点でツールが使えるようになります。",
  },
  ko: {
    "settings.mcp.ofOneHint":
      "이 크리처에게 도구를 주는 서버입니다. 여기의 스위치는 이 크리처에만 적용되고, 대화와 함께 저장됩니다.",
    "settings.mcp.ofOneNone": "아직 MCP 서버가 없습니다.",
    "settings.mcp.waiting": "다음 메시지 때 연결합니다",
    "settings.mcp.again": "다시 시도",
    "settings.mcp.addForOne": "이 크리처에만 추가",
    "settings.mcp.whose.everyone": "모든 크리처",
    "settings.mcp.whose.config": "설정 파일에서",
    "settings.mcp.whose.session": "이 크리처만",
    "settings.mcp.connected": "연결됨 · 도구 {n}개",
    "settings.mcp.paste":
      "서버의 README에 있는 내용을 붙여 넣으세요. Claude나 Cursor용 JSON, 명령, 주소 모두 됩니다.",
    "settings.mcp.addPasted": "추가",
    "settings.mcp.blanks": "README가 비워 둔 부분입니다. 비워 두면 적힌 그대로 둡니다.",
    "settings.mcp.replaces": "이미 있어서 바꿉니다: {names}",
    "settings.mcp.byFields": "또는 항목을 직접 입력",
    "settings.mcp.try": "테스트",
    "settings.mcp.starting": "시작 중입니다. 처음에는 내려받느라 몇 분 걸릴 수 있습니다.",
    "settings.mcp.connecting": "연결 중…",
    "settings.mcp.cwd": "폴더",
    "settings.mcp.cwdHint":
      "프로그램을 실행할 폴더입니다. 비워 두면 이 서버를 쓰는 크리처의 작업 폴더에서 실행합니다.",
    "settings.mcp.connectTimeoutHint":
      "응답을 기다리는 최대 시간(초). 비우면 턴은 20초 기다린 뒤 먼저 진행되고, 응답이 오면 도구가 나타납니다.",
  },
  de: {
    "settings.mcp.ofOneHint":
      "Server mit Werkzeugen für diese Kreatur. Ein Schalter hier gilt nur für sie und bleibt mit der Unterhaltung gespeichert.",
    "settings.mcp.ofOneNone": "Sie hat noch keinen MCP-Server.",
    "settings.mcp.waiting": "Verbindet sich mit der nächsten Nachricht",
    "settings.mcp.again": "Noch einmal",
    "settings.mcp.addForOne": "Nur für diese Kreatur hinzufügen",
    "settings.mcp.whose.everyone": "für alle Kreaturen",
    "settings.mcp.whose.config": "aus ihrer Konfiguration",
    "settings.mcp.whose.session": "nur diese",
    "settings.mcp.connected": ({ n }) => `Verbunden · ${n} ${n === 1 ? "Werkzeug" : "Werkzeuge"}`,
    "settings.mcp.paste":
      "Füge ein, was die README des Servers angibt: das JSON für Claude oder Cursor, einen Befehl oder eine Adresse.",
    "settings.mcp.addPasted": "Hinzufügen",
    "settings.mcp.blanks":
      "Das überlässt die README dir. Was leer bleibt, bleibt, wie es dort steht.",
    "settings.mcp.replaces": "Gibt es schon und wird ersetzt: {names}",
    "settings.mcp.byFields": "Oder die Felder ausfüllen",
    "settings.mcp.try": "Testen",
    "settings.mcp.starting":
      "Startet. Beim ersten Mal wird der Server vielleicht erst heruntergeladen; das kann ein paar Minuten dauern.",
    "settings.mcp.connecting": "Verbindet…",
    "settings.mcp.cwd": "Ordner",
    "settings.mcp.cwdHint":
      "Wo das Programm läuft. Leer: der Arbeitsordner der Kreatur, die es benutzt.",
    "settings.mcp.connectTimeoutHint":
      "Sekunden, die er bis zur Antwort brauchen darf. Leer: Eine Runde wartet 20 Sekunden und geht dann weiter; die Werkzeuge kommen, sobald er antwortet.",
  },
}
