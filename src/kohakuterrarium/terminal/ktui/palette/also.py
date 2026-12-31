"""Other words by which a command, or a page of the web page, is looked for in the palette, in
the six languages of KT."""

# by the name of the command
COMMANDS = {
    "bud": (
        "become two split divide twin duplicate copy clone second branch off parallel fork 分化 出芽 "
        "分身 複製 兩隻 分頭 另一隻 复制 两只 分头 另一只 分ける 分身 複製 もう一つ 芽 나누기 복제 분신 둘 teilen "
        "verdoppeln kopie klon ableger"
    ),
    "give-back": (
        "take back return merge learned leave 收回 交回 合併 合并 回收 戻す 返す 回収 돌려주기 거두기 zurückgeben "
        "zurückholen"
    ),
    "new": (
        "start chat conversation agent begin task 開始 新增 聊天 對話 任務 新對話 开始 新建 对话 任务 "
        "新对话 新規 チャット 会話 タスク 시작 새로 채팅 대화 작업 starten neu gespräch aufgabe"
    ),
    "resume": (
        "saved sessions past old conversations archive resume search 紀錄 記錄 以前 舊的 對話 "
        "儲存 恢復 搜尋 记录 旧的 对话 保存 恢复 搜索 記録 過去 会話 再開 検索 기록 지난 이전 대화 저장 재개 검색 gespeichert "
        "vergangene alte gespräche archiv fortsetzen suche history open load 歷史 历史 "
        "履歴 verlauf"
    ),
    "sessions": (
        "delete remove session clean up pin hide archive put away list history 刪除 刪掉 移除 清掉 "
        "清理 刪除對話 刪掉對話 刪除工作階段 釘選 隱藏 封存 收起 清單 所有工作階段 工作階段 對話 歷史 删除 删掉 删除对话 删掉对话 删除会话 置顶 "
        "置顶 固定 隐藏 归档 列表 所有会话 会话 对话 历史 削除 消す 片付け ピン 非表示 アーカイブ 一覧 セッション 履歴 삭제 지우기 정리 고정 숨기기 보관 목록 세션 "
        "기록 löschen entfernen aufräumen anheften ausblenden archivieren liste sitzung verlauf"
    ),
    "deleted": (
        "restore undo undelete recover trash bin bring back delete remove 復原 還原 救回 誤刪 刪除 "
        "垃圾桶 回收 恢复 还原 误删 删除 回收站 復元 元に戻す 削除 ゴミ箱 복원 되살리기 삭제 휴지통 wiederherstellen "
        "zurückholen gelöscht löschen papierkorb"
    ),
    "find": (
        "search look for decision decided message 搜尋 尋找 找 查找 決定 訊息 搜索 决定 消息 検索 探す "
        "メッセージ 검색 찾기 결정 메시지 suchen finden entscheidung nachricht"
    ),
    "attach": (
        "file give image picture photo upload screenshot pdf document 檔案 給檔案 圖片 照片 "
        "附件 附加 上傳 截圖 文件 给文件 图片 上传 截图 文档 ファイル 画像 写真 添付 アップロード スクリーンショット 파일 이미지 사진 첨부 "
        "업로드 스크린샷 datei bild foto anhang hochladen bildschirmfoto"
    ),
    "agents": (
        "tasks jobs bg background sub-agents running 工作 任務 背景 子代理 執行中 任务 后台 运行中 タスク "
        "ジョブ バックグラウンド 実行中 작업 백그라운드 실행 중 aufgaben hintergrund laufend"
    ),
    "compact": (
        "summarize shorten context full 壓縮 摘要 上下文 太長 滿了 压缩 太长 满了 圧縮 要約 コンテキスト 압축 요약 "
        "컨텍스트 verdichten zusammenfassen kontext"
    ),
    "config": (
        "settings preferences options 設定 偏好 選項 设置 选项 環境設定 オプション 설정 환경설정 옵션 "
        "einstellungen optionen"
    ),
    "exit": (
        "quit q bye leave close 離開 退出 結束 關閉 离开 结束 关闭 終了 閉じる 出る 종료 나가기 닫기 beenden "
        "verlassen schließen"
    ),
    "keys": (
        "shortcuts hotkeys keyboard 快捷鍵 快速鍵 按鍵 鍵盤 快捷键 按键 键盘 ショートカット キー キーボード 단축키 "
        "키보드 tastenkürzel tastatur"
    ),
    "logs": (
        "errors debug problem broken 記錄 日誌 錯誤 除錯 問題 壞掉 日志 记录 错误 调试 问题 坏了 ログ エラー "
        "デバッグ 로그 오류 디버그 문제 protokoll fehler"
    ),
    "now": (
        "read later attention channel wake 現在讀 晚點讀 稍後 頻道 立刻讀 现在读 稍后读 频道 今すぐ読む 後で読む チャンネル "
        "지금 읽기 나중에 채널 jetzt lesen später kanal"
    ),
    "older": "history earlier previous 更早 以前 之前 較舊 较旧 過去 古い 이전 예전 frühere ältere",
    "renderer": (
        "mode inline fullscreen layout 全螢幕 版面 模式 全屏 布局 全画面 レイアウト モード 전체 화면 레이아웃 모드 "
        "vollbild anordnung modus"
    ),
    "setup": (
        "model provider key login subscription api 模型 供應商 提供者 金鑰 登入 訂閱 供应商 提供商 密钥 "
        "登录 订阅 モデル プロバイダー キー ログイン サブスクリプション 모델 제공자 키 로그인 구독 modell anbieter "
        "schlüssel anmeldung abo first run tutorial demo help guide learn begin 教學 "
        "導覽 示範 說明 新手 怎麼用 練習 教程 导览 演示 说明 怎么用 练习 チュートリアル デモ 使い方 初めて 튜토리얼 데모 사용법 연습 처음 "
        "hilfe anleitung üben einstieg"
    ),
    "lesson": (
        "learn teach how to use tutorial guide show help begin beginner 教學 示範 怎麼用 新手 說明 導覽 "
        "学习 演示 怎么用 说明 导览 使い方 案内 ヘルプ 初めて 사용법 안내 배우기 처음 anleitung lernen zeigen hilfe"
    ),
    "login": (
        "model provider key login subscription api 模型 供應商 提供者 金鑰 登入 訂閱 供应商 提供商 密钥 "
        "登录 订阅 モデル プロバイダー キー ログイン サブスクリプション 모델 제공자 키 로그인 구독 modell anbieter "
        "schlüssel anmeldung abo"
    ),
    "stop": "kill end 停止 結束 終止 结束 终止 終了 중지 종료 anhalten beenden",
    "theme": (
        "color colour dark light night 顏色 配色 深色 淺色 暗色 颜色 浅色 色 ダーク ライト 색 색상 어두운 밝은 "
        "farbe farben dunkel hell"
    ),
    "copy": "clipboard 複製 剪貼簿 复制 剪贴板 コピー クリップボード 복사 클립보드 kopieren zwischenablage",
    "export": (
        "save download markdown html file 匯出 儲存 下載 檔案 导出 保存 下载 文件 書き出し ダウンロード 내보내기 "
        "저장 다운로드 exportieren speichern herunterladen"
    ),
    "rename": "title name 改名 重新命名 標題 名稱 重命名 标题 名称 名前 変更 タイトル 이름 변경 제목 umbenennen titel",
    "help": (
        "help documentation docs manual how to 說明 文件 教學 幫助 手冊 怎麼用 说明 文档 教程 帮助 手册 "
        "怎么用 ヘルプ 文書 マニュアル 使い方 도움말 문서 설명서 사용법 hilfe dokumentation anleitung"
    ),
    "focus": "switch creature 切換 生物 切换 切り替え クリーチャー 전환 크리처 wechseln kreatur",
    "gems": (
        "gem assistant always on schedule daily wake timer 助手 助理 排程 每天 定時 自動 喚醒 寶石 "
        "日程 定时 自动 唤醒 宝石 アシスタント 予定 毎日 定期 目覚め 비서 일정 매일 정기 자동 깨우기 보석 assistent "
        "zeitplan täglich automatisch wecken edelstein chat app discord telegram qq "
        "bot message messenger group 聊天軟體 機器人 訊息 群組 通訊 聊天软件 机器人 消息 群组 通讯 チャットアプリ "
        "ボット メッセージ グループ 채팅 앱 봇 메시지 그룹 chat-app nachricht gruppe"
    ),
    "pearls": (
        "canvas artifact page document code image picture made files 畫布 作品 成品 頁面 文件 "
        "圖片 檔案 画布 页面 文档 图片 キャンバス ページ 文書 画像 ファイル 캔버스 작품 페이지 문서 그림 파일 leinwand werke "
        "seite dokument bild dateien"
    ),
    "studio": (
        "edit create creature tool plugin module workspace code 編輯 製作 建立 生物 工具 外掛 "
        "工作室 编辑 制作 新建 插件 編集 作成 クリーチャー ツール プラグイン スタジオ 편집 만들기 크리처 도구 플러그인 스튜디오 "
        "bearbeiten erstellen kreatur werkzeug new make build change 新生物 新的生物 建立生物 "
        "新增生物 做生物 造生物 改生物 修改生物 養生物 创建生物 养生物 新しいクリーチャー クリーチャーを作る クリーチャーを変える 새 바꾸기 "
        "neue bauen ändern password login account key secret 密碼 帳號 登入 金鑰 密码 账号 登录 密钥 "
        "パスワード ログイン 비밀번호 로그인 passwort anmeldung schlüssel"
    ),
    "logout": (
        "sign out leave account forget token password 登出 忘記 密碼 帳號 退出登录 忘记 密码 账号 ログアウト サインアウト "
        "忘れる 로그아웃 잊기 계정 abmelden vergessen konto"
    ),
    "sticker": (
        "picture emoji fun gif 貼圖 圖片 表情 贴纸 贴图 图片 スタンプ 絵文字 스티커 이모티콘 aufkleber bild"
    ),
    "parts": (
        "left out missing plugin tool copy foreign trust use all 部分 略過 缺少 外掛 工具 別人 外來 信任 "
        "跳过 插件 别人 外来 使われていない 部品 プラグイン ツール 信頼 제외 부분 플러그인 도구 신뢰 ausgelassen "
        "teile fehlt werkzeug vertrauen"
    ),
    "give": (
        "share send copy colleague account person user 給 送 分享 傳給 別人 同事 副本 帳號 给 "
        "传给 别人 账号 渡す 共有 送る コピー 同僚 アカウント 주기 공유 보내기 사본 동료 계정 geben teilen "
        "senden kopie kollege konto"
    ),
    "usage": (
        "statistics usage tokens cost metrics numbers 統計 用量 花費 費用 數字 代幣 统计 花费 费用 数字 "
        "令牌 使用量 料金 トークン 통계 사용량 비용 요금 토큰 statistik verbrauch kosten zahlen"
    ),
    "look": (
        "picture figure character avatar dragon girl face 圖片 形象 外觀 樣子 頭像 角色 桌寵 图片 "
        "外观 样子 头像 桌宠 絵 見た目 姿 アイコン キャラクター 그림 모습 아바타 캐릭터 bild figur aussehen"
    ),
    "space": (
        "config files folder path where yaml deleted disk pictures log storage "
        "space backup are my 檔案 路徑 資料夾 在哪 磁碟 空間 刪除 圖片 設定檔 記錄 日誌 儲存 檔案在哪 我的檔案 記錄檔 備份 "
        "文件 路径 文件夹 磁盘 空间 删除 图片 配置 日志 存储 文件在哪 我的文件 日志文件 备份 ファイル フォルダー 場所 どこ パス ディスク "
        "削除 画像 設定 ログ 容量 バックアップ 保存場所 파일 폴더 위치 어디 경로 디스크 삭제 그림 설정 로그 용량 백업 내 dateien "
        "ordner wo pfad festplatte löschen bilder konfiguration logs speicher "
        "sicherung meine rubbish trash garbage 垃圾 清理 ゴミ 쓰레기 müll"
    ),
    "machines": (
        "site cluster node lab machine worker 機器 電腦 叢集 節點 站點 机器 电脑 集群 节点 站点 マシン "
        "コンピューター クラスター ノード サイト 기계 컴퓨터 클러스터 노드 사이트 rechner maschine knoten standort"
    ),
    "invite": (
        "symbiont kt-link connect invite claude code codex agy antigravity outside agent 連接 连接 つなぐ 연결 verbinden "
        "共生者 共生體 外部 代理 邀請 共生体 邀请 "
        "シンビオント エージェント 招待 심비온트 외부 에이전트 초대 fremder einladen"
    ),
    "model": (
        "preset profile default model another switch cheaper cost expensive effort "
        "模型 預設集 別的模型 換模型 便宜 太貴 費用 默认 预设 别的模型 换模型 太贵 费用 モデル 既定 別のモデル 変更 安い 高い 모델 기본 "
        "다른 바꾸기 싼 비싼 비용 modell standard anderes wechseln günstig teuer kosten"
    ),
    "jobs": (
        "background running tasks 背景 執行中 任務 工作 后台 运行中 任务 バックグラウンド 実行中 タスク 백그라운드 실행 "
        "중 작업 hintergrund laufend aufgaben"
    ),
    "workspace": (
        "folder directory project path 資料夾 專案 目錄 路徑 工作區 文件夹 项目 目录 路径 工作区 フォルダー "
        "プロジェクト パス 폴더 프로젝트 경로 ordner projekt pfad"
    ),
    "drives": (
        "schedule timer daily goal repeat 排程 定時 每天 目標 重複 定时 目标 重复 计划 予定 毎日 繰り返し 일정 "
        "매일 목표 반복 zeitplan täglich ziel wiederholen"
    ),
    "triggers": (
        "schedule timer wake 排程 定時 喚醒 觸發 定时 唤醒 触发 予定 タイマー 起動 일정 타이머 깨우기 zeitplan "
        "wecken"
    ),
    "clear": (
        "reset empty forget start over 清空 清除 重來 忘記 重来 忘记 消去 クリア やり直す 지우기 초기화 다시 "
        "leeren löschen neu"
    ),
    "edit": (
        "change message correct undo 修改 編輯 訊息 復原 重來 编辑 消息 撤销 重来 編集 直す 元に戻す 수정 편집 "
        "되돌리기 ändern bearbeiten rückgängig"
    ),
    "branch": (
        "undo version earlier go back 分支 版本 復原 回去 撤销 分岐 バージョン 元に戻す 분기 버전 되돌리기 zweig "
        "rückgängig"
    ),
    "regen": (
        "again retry another answer 重新產生 重試 再一次 重新生成 重试 再生成 もう一度 やり直し 다시 생성 재시도 neu "
        "erzeugen nochmal"
    ),
    "memory": (
        "notes remember scratchpad 記憶 筆記 記住 记忆 笔记 记住 メモ 覚える 기억 메모 gedächtnis "
        "notizen merken"
    ),
    "status": (
        "state tokens context cost 狀態 用量 上下文 費用 状态 费用 状態 使用量 コンテキスト 상태 사용량 컨텍스트 비용 "
        "zustand verbrauch kontext kosten"
    ),
}

# by the section of the Settings page of ktui
SECTIONS = {
    "model": (
        "preset profile default model another switch cheaper cost expensive effort "
        "模型 預設集 別的模型 換模型 便宜 太貴 費用 默认 预设 别的模型 换模型 太贵 费用 モデル 既定 別のモデル 変更 安い 高い 모델 기본 "
        "다른 바꾸기 싼 비싼 비용 modell standard anderes wechseln günstig teuer kosten"
    ),
    "plugins": (
        "tools plugins search backend defaults 工具 外掛 搜尋 插件 搜索 ツール プラグイン 検索 도구 플러그인 "
        "검색 werkzeuge suche"
    ),
    "tools": "server tools 伺服器 工具 服务器 サーバー ツール 서버 도구 werkzeuge",
    "folder": (
        "folder directory project path 資料夾 專案 目錄 路徑 工作區 文件夹 项目 目录 路径 工作区 フォルダー "
        "プロジェクト パス 폴더 프로젝트 경로 ordner projekt pfad"
    ),
    "triggers": (
        "schedule timer wake 排程 定時 喚醒 觸發 定时 唤醒 触发 予定 タイマー 起動 일정 타이머 깨우기 zeitplan "
        "wecken"
    ),
    "models": (
        "preset profile default model another switch cheaper cost expensive effort "
        "模型 預設集 別的模型 換模型 便宜 太貴 費用 默认 预设 别的模型 换模型 太贵 费用 モデル 既定 別のモデル 変更 安い 高い 모델 기본 "
        "다른 바꾸기 싼 비싼 비용 modell standard anderes wechseln günstig teuer kosten"
    ),
    "providers": (
        "api key token oauth login backend subscription model usage quota cost "
        "money expensive 金鑰 密鑰 登入 訂閱 模型 來源 提供者 用量 額度 費用 花費 太貴 錢 密钥 登录 订阅 来源 提供商 额度 "
        "费用 花费 太贵 钱 キー ログイン サブスク モデル 使用量 料金 高い 키 로그인 구독 모델 사용량 비용 비싼 요금 schlüssel "
        "anmelden abo modell nutzung kosten teuer geld"
    ),
    "mcp": "server tools 伺服器 工具 服务器 サーバー ツール 서버 도구 werkzeuge",
    "behaviour": (
        "ask approval permission asking open file session summary drive spawn "
        "limits restart stuck hang runtime reboot 詢問 一直問 允許 許可 權限 開著的檔案 摘要 驅力 數量 上限 "
        "重新啟動 卡住 生物執行 重啟 重開 询问 一直问 允许 许可 权限 打开的文件 驱力 数量 重启 生物运行 重新启动 重开 確認 聞かない "
        "開いているファイル 要約 ドライブ 再起動 止まった リスタート 묻기 확인 허락 권한 열린 파일 요약 드라이브 제한 다시 시작 멈춤 재시작 "
        "fragen erlauben erlaubnis offene datei zusammenfassung grenzen neustart "
        "hängt neu starten"
    ),
    "look": (
        "theme dark light language zoom font text too small size colour color "
        "layout phone picture pet overlay 深色 淺色 暗色 主題 語言 字體 字型 字太小 字太大 縮放 顏色 版面 圖片 "
        "桌寵 寵物 浅色 主题 语言 字体 缩放 颜色 布局 图片 桌宠 宠物 テーマ ダーク ライト 言語 文字 フォント 小さい 拡大 色 レイアウト "
        "画像 ペット 테마 어두운 밝은 언어 글자 글꼴 작은 확대 색 레이아웃 그림 펫 design dunkel hell sprache "
        "schrift klein farbe ansicht bild haustier sound badge alert attention "
        "quiet silent mute noise loud 聲音 提醒 提示 安靜 靜音 太吵 吵 打擾 声音 安静 静音 打扰 音 通知 静か "
        "うるさい 消音 소리 알림 조용히 시끄러운 음소거 ton benachrichtigung leise ruhig laut stumm"
    ),
    "KT itself": (
        "update version upgrade about channel diagnostics problem broken log files "
        "更新 升級 版本 關於 診斷 壞掉 問題 記錄 軟體 記錄檔 日誌 升级 关于 诊断 坏了 问题 日志 软件 日志文件 アップデート バージョン "
        "診断 ログ 情報 ログファイル 업데이트 버전 진단 문제 로그 정보 파일 aktualisieren diagnose über "
        "protokoll autostart boot login restart computer background server 開機 登入 "
        "自動啟動 重新開機 背景 伺服器 开机 登录 自启动 自动启动 重启 后台 服务器 自動起動 ログイン 再起動 バックグラウンド サーバー 자동 "
        "시작 로그인 부팅 재시작 백그라운드 서버 anmelden anmeldung neustart hintergrund"
    ),
    "cost": (
        "statistics usage tokens cost metrics numbers 統計 用量 花費 費用 數字 代幣 统计 花费 费用 数字 "
        "令牌 使用量 料金 トークン 통계 사용량 비용 요금 토큰 statistik verbrauch kosten zahlen"
    ),
    "packages": (
        "packages install marketplace market plugins creatures extensions browse "
        "update kt-biome 安裝 套件 市集 外掛 擴充 生物 更新 安装 包 市场 插件 扩展 インストール パッケージ マーケット "
        "プラグイン 拡張 설치 패키지 마켓 플러그인 확장 업데이트 installieren pakete marktplatz "
        "erweiterungen aktualisieren"
    ),
}

# by the page or the section of the settings of the web page
PLACES = {
    "notifications": (
        "sound badge alert attention quiet silent mute noise loud 聲音 提醒 提示 安靜 靜音 太吵 "
        "吵 打擾 声音 安静 静音 打扰 音 通知 静か うるさい 消音 소리 알림 조용히 시끄러운 음소거 ton benachrichtigung "
        "leise ruhig laut stumm"
    ),
    "desktop": (
        "tray startup shortcut terminal keychain 系統匣 開機 快速鍵 終端機 視窗 托盘 开机 快捷键 终端 窗口 "
        "トレイ 起動 ショートカット ターミナル 트레이 시작 단축키 터미널 infobereich autostart tastenkürzel"
    ),
    "startup": (
        "autostart boot login restart computer background server 開機 登入 自動啟動 重新開機 背景 "
        "伺服器 开机 登录 自启动 自动启动 重启 后台 服务器 自動起動 ログイン 再起動 バックグラウンド サーバー 자동 시작 로그인 부팅 재시작 "
        "백그라운드 서버 anmelden anmeldung neustart hintergrund"
    ),
    "remote": (
        "phone mobile tablet qr tunnel device pair outside network chatgpt away 手機 "
        "平板 掃碼 遠端 裝置 配對 網路 外面 出門 在外面使用 手机 扫码 远程 设备 配对 网络 出门 スマホ 携帯 タブレット 外出先 リモート "
        "端末 ペアリング ネットワーク 휴대폰 태블릿 밖 원격 기기 페어링 네트워크 handy gerät koppeln außen "
        "unterwegs netzwerk"
    ),
    "runtime": (
        "ask approval permission asking open file session summary drive spawn "
        "limits restart stuck hang runtime reboot 詢問 一直問 允許 許可 權限 開著的檔案 摘要 驅力 數量 上限 "
        "重新啟動 卡住 生物執行 重啟 重開 询问 一直问 允许 许可 权限 打开的文件 驱力 数量 重启 生物运行 重新启动 重开 確認 聞かない "
        "開いているファイル 要約 ドライブ 再起動 止まった リスタート 묻기 확인 허락 권한 열린 파일 요약 드라이브 제한 다시 시작 멈춤 재시작 "
        "fragen erlauben erlaubnis offene datei zusammenfassung grenzen neustart "
        "hängt neu starten"
    ),
    "computer": (
        "computer use desktop mouse keyboard docker wsl browser 桌面 滑鼠 鍵盤 瀏覽器 螢幕 鼠标 "
        "键盘 浏览器 屏幕 デスクトップ マウス キーボード ブラウザー 画面 바탕화면 마우스 키보드 브라우저 화면 bildschirm maus "
        "tastatur"
    ),
    "account": (
        "login password user family share people 登入 密碼 使用者 家人 分享 別人 登录 密码 用户 别人 "
        "ログイン パスワード ユーザー 家族 共有 로그인 비밀번호 사용자 가족 공유 anmelden passwort benutzer "
        "familie teilen"
    ),
    "software": (
        "update version upgrade about channel diagnostics problem broken log files "
        "更新 升級 版本 關於 診斷 壞掉 問題 記錄 軟體 記錄檔 日誌 升级 关于 诊断 坏了 问题 日志 软件 日志文件 アップデート バージョン "
        "診断 ログ 情報 ログファイル 업데이트 버전 진단 문제 로그 정보 파일 aktualisieren diagnose über "
        "protokoll"
    ),
    "storage": (
        "config files folder path where yaml deleted disk pictures log storage "
        "space backup are my 檔案 路徑 資料夾 在哪 磁碟 空間 刪除 圖片 設定檔 記錄 日誌 儲存 檔案在哪 我的檔案 記錄檔 備份 "
        "文件 路径 文件夹 磁盘 空间 删除 图片 配置 日志 存储 文件在哪 我的文件 日志文件 备份 ファイル フォルダー 場所 どこ パス ディスク "
        "削除 画像 設定 ログ 容量 バックアップ 保存場所 파일 폴더 위치 어디 경로 디스크 삭제 그림 설정 로그 용량 백업 내 dateien "
        "ordner wo pfad festplatte löschen bilder konfiguration logs speicher "
        "sicherung meine"
    ),
    "audit": (
        "audit security open permission approval safe risk 安全 權限 允許 檢查 風險 权限 允许 检查 "
        "风险 権限 許可 リスク 보안 권한 허용 위험 sicherheit rechte erlauben risiko"
    ),
    "modules": (
        "tools plugins search backend defaults 工具 外掛 搜尋 插件 搜索 ツール プラグイン 検索 도구 플러그인 "
        "검색 werkzeuge suche"
    ),
    "waiting": (
        "questions decide approve answer waiting proposal review ask 問題 決定 提案 批准 回答 "
        "等待 问题 决定 質問 判断 承認 待ち 질문 결정 제안 승인 답변 대기 fragen entscheiden freigeben "
        "antworten warten vorschlag"
    ),
    "admin": (
        "users accounts invitations people members 使用者 帳號 邀請 成員 管理員 用户 账号 邀请 成员 管理员 "
        "ユーザー アカウント 招待 メンバー 管理者 사용자 계정 초대 구성원 관리자 benutzer konten einladungen "
        "mitglieder verwaltung"
    ),
    "guide": (
        "help documentation docs manual how to 說明 文件 教學 幫助 手冊 怎麼用 说明 文档 教程 帮助 手册 "
        "怎么用 ヘルプ 文書 マニュアル 使い方 도움말 문서 설명서 사용법 hilfe dokumentation anleitung"
    ),
    "tutorial": (
        "learn help practice guide lesson demo introduction 教學 導覽 學習 練習 說明 示範 新手 教程 "
        "导览 学习 练习 说明 演示 学ぶ ヘルプ 案内 デモ 入門 배우기 도움말 연습 안내 데모 입문 lernen hilfe üben "
        "anleitung einführung"
    ),
    "library": (
        "packages install marketplace market plugins creatures extensions browse "
        "update kt-biome 安裝 套件 市集 外掛 擴充 生物 更新 安装 包 市场 插件 扩展 インストール パッケージ マーケット "
        "プラグイン 拡張 설치 패키지 마켓 플러그인 확장 업데이트 installieren pakete marktplatz "
        "erweiterungen aktualisieren"
    ),
    "desk": (
        "theme dark light language zoom font text too small size colour color "
        "layout phone picture pet overlay 深色 淺色 暗色 主題 語言 字體 字型 字太小 字太大 縮放 顏色 版面 圖片 "
        "桌寵 寵物 浅色 主题 语言 字体 缩放 颜色 布局 图片 桌宠 宠物 テーマ ダーク ライト 言語 文字 フォント 小さい 拡大 色 レイアウト "
        "画像 ペット 테마 어두운 밝은 언어 글자 글꼴 작은 확대 색 레이아웃 그림 펫 design dunkel hell sprache "
        "schrift klein farbe ansicht bild haustier"
    ),
    "history": (
        "saved sessions past old conversations archive resume search 紀錄 記錄 以前 舊的 對話 "
        "儲存 恢復 搜尋 记录 旧的 对话 保存 恢复 搜索 記録 過去 会話 再開 検索 기록 지난 이전 대화 저장 재개 검색 gespeichert "
        "vergangene alte gespräche archiv fortsetzen suche compare diff import open "
        "file give copy share colleague 比較 匯入 開啟檔案 分享 給別人 比较 导入 打开文件 共享 共有 読み込む 비교 "
        "공유 가져오기 vergleichen teilen importieren"
    ),
    "remove": (
        "remove creature delete take out 移除生物 刪除生物 拿掉生物 趕走 删除生物 クリーチャーを外す クリーチャーを削除 "
        "크리처 제거 삭제 kreatur entfernen löschen"
    ),
}

__all__ = ["COMMANDS", "PLACES", "SECTIONS"]
