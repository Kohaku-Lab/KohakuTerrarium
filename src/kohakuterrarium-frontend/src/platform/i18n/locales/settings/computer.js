/** The words of the settings of the browser and of computer use. */
export default {
  en: {
    "computer.stage.driver":
      "Downloading the component that controls the browser: {now} of {of} MB.",
    "browser.title": "Browser",
    "browser.hint":
      "Creatures open websites, read them, click and type there. It is a browser of KohakuTerrarium's own, not the one you use.",
    "browser.open": "Creatures have a browser",
    "browser.open.hint":
      "Applies to every creature, those that run too. A creature can be set otherwise in its plugin “browser”.",
    "browser.open.missing": "Not ready yet, so creatures cannot use it. Press the button below.",
    "browser.program": "Browser program",
    "browser.program.here": "{name} is here.",
    "browser.program.system":
      "The program {name} of this computer is used, apart from your own tabs and logins.",
    "browser.program.none": "There is no browser here yet.",
    "browser.program.driver":
      "{name} is here. The component that controls it is still missing, {size} MB.",
    "browser.program.notHere": "There is no browser for this kind of computer.",
    "browser.program.starting": "Starting.",
    "browser.program.failed": "It did not work: {detail}. What has arrived is kept.",
    "browser.program.lacks":
      "Chromium needs system libraries that are missing. An administrator gets them with: {command}",
    "browser.program.oneApp":
      "While a creature uses it, your own {name} does not open: a click on its icon does nothing, and links can end up in the creature's browser, because macOS takes both for one app. Chromium has no such clash.",
    "browser.program.newer": "A newer version is available.",
    "browser.program.update": "Update",
    "browser.program.goOn": "Go on",
    "browser.program.setUp": "Install ({size} MB)",
    "browser.program.download": "Download Chromium ({size} MB)",
    "browser.program.remove": "Delete Chromium",
    "browser.logins": "Logins to websites",
    "browser.logins.hint":
      "For websites that ask for an account. Sign in once here, and all creatures with the browser are signed in; the login stays on this computer, apart from your own browser. The window opens on the computer KohakuTerrarium runs on. Tick “Stay signed in” where a website offers it.",
    "browser.logins.signIn": "Sign in in a window",
    "browser.logins.here": "Sign in here",
    "browser.logins.hereDone": "Done",
    "browser.logins.open":
      "The window is open. Creatures wait with the browser until it is closed.",
    "browser.logins.done": "Done, close the window",
    "browser.logins.signedIn": "Signed in to {sites}.",
    "browser.logins.elsewhere":
      "Logins made in {others} do not count in {name}: sign in again. The old ones stay until you empty them.",
    "browser.program.otherPython":
      "KohakuTerrarium runs on another version of Python since its update. The component that controls {name} has to be downloaded again, {size} MB.",
    "browser.program.use": "Browser that is used",
    "browser.logins.noScreen": "This computer has no screen to show a window on.",
    "browser.logins.empty": "Empty it",
    "browser.logins.empty.confirm": "Forget all logins and everything websites stored here?",
    "computer.places.title": "Where creatures work",
    "computer.places.hint":
      "A screen on which creatures use programs with mouse and keyboard. Every creature may use the places that are on. With several, the first one turned on is the usual one.",
    "computer.place.linux.docker.hint":
      "Every creature gets a desktop in a container, apart from your files. Needs Docker.",
    "computer.place.linux.wsl.hint":
      "The same without Docker, in a small Linux system of its own. Your own WSL systems are left alone.",
    "computer.place.linux.direct.hint":
      "An invisible screen beside yours, with the programs of that computer.",
    "computer.place.android.hint":
      "Each creature gets a phone of its own in Google's emulator, without a window, apart from your phone and your files. The project folder is not on it.",
    "computer.place.windows.background.hint":
      "Recommended on Windows. Creatures open programs in windows behind yours. Your mouse, your keyboard and the window you are in stay yours.",
    "computer.place.windows.seat.hint":
      "A second desktop of this Windows with its own mouse, keyboard and front window, for 3D, drawing and games. You do not see it on your monitors; watch it beside the conversation.",
    "computer.place.macos.background.hint":
      "Recommended on a Mac. Creatures open programs in windows behind yours. Your mouse, your keyboard and the window you are in stay yours.",
    "computer.mac.fact.tried":
      "New: tried by a script on Macs with macOS 15 and 26, not by a person yet. Tell us what does not work.",
    "computer.mac.fact.programs":
      "Clicks, typing, shortcuts and menus work in most programs. Programs that draw their whole window themselves, such as games, may miss some, and those made with Tk take no clicks.",
    "computer.mac.fact.yours":
      "A creature uses a window of yours when you ask for it, and waits while you work in it. It never quits a program that has windows of yours.",
    "computer.mac.fact.sound":
      "From macOS 14.2 on the creature hears what the programs it opened play. It does not hear a program you use too. macOS may ask you for it at the first time.",
    "computer.mac.fact.unsaved":
      "A window with unsaved work stays open when the session stops, and asks you.",
    "computer.mac.allow":
      "macOS asks you to allow this for {app}: two switches in System Settings > Privacy & Security.",
    "computer.mac.accessibility": "Accessibility",
    "computer.mac.accessibility.for": "for clicks, keys and menus",
    "computer.mac.screen": "Screen & System Audio Recording",
    "computer.mac.screen.for": "for pictures of the windows",
    "computer.mac.on": "Allowed",
    "computer.mac.off": "Not allowed yet",
    "computer.mac.open": "Open System Settings",
    "computer.mac.again":
      "The switch is on and it still says “Not allowed yet”? Take {app} out of that list with −, then press the button again. macOS forgets it when an app without a signature was updated.",
    "computer.experimental": "Experimental",
    "computer.background.fact.programs":
      "VS Code, Obsidian and programs like them can be used fully when a creature starts them. Most others take clicks and typing, Chrome and Edge only clicks.",
    "computer.background.fact.yours":
      "A creature uses a window of yours when you ask for it, and waits while you work in it.",
    "computer.background.fact.sound":
      "The creature hears what its own programs play, also apps from the Microsoft Store. It does not hear a program you use too.",
    "computer.background.fact.unsaved":
      "A program with unsaved work stays open when the session stops.",
    "computer.seat.facts": "What to know",
    "computer.seat.fact.account":
      "It is not isolated from you: it runs under your Windows account, so creatures reach your files, your programs and the websites you are signed in to. For a separate place take a Linux desktop.",
    "computer.seat.fact.administrator":
      "Windows asks for an administrator once. Windows Home does not have this.",
    "computer.seat.fact.password":
      "Windows may ask for your password, not the PIN, after each restart and after sleep. KohakuTerrarium never sees it.",
    "computer.seat.fact.one":
      "There is one seat per computer. While it is open, the computer cannot be restarted or shut down; sign the seat out first.",
    "computer.seat.fact.startup":
      "Programs that start with Windows start there once more and need memory.",
    "computer.seat.open": "Open the seat",
    "computer.seat.off": "Switch off",
    "computer.seat.off.confirm":
      "Sign the seat out and switch second seats off? What is not saved there is lost. Windows asks for an administrator.",
    "computer.seat.signOut": "Sign the seat out",
    "computer.seat.signOut.confirm":
      "End the seat with every program in it? What is not saved there is lost.",
    "computer.seat.sound": "Hear the seat",
    "computer.seat.card":
      "{program} runs on {card}; {better} is the stronger card. Creatures are told how to start it there.",
    "computer.reason.seat_off":
      "Off. Opening it asks for an administrator, then perhaps for your password.",
    "computer.reason.seat_closed": "Not open. Opening it may ask for your Windows password.",
    "computer.reason.windows_home": "Windows Home has no second seat.",
    "computer.stage.administrator": "Windows asks for an administrator now.",
    "computer.stage.password":
      "Opening the seat. If Windows asks for your password on this computer, type the password, not the PIN.",
    "computer.stage.clickFirst":
      "Click into the password field of Windows first, then type the password, not the PIN.",
    "computer.stage.refused": "the administrator did not agree",
    "computer.stage.notOpened": "the password question was closed, or the password was wrong",
    "computer.stage.noAnswer": "nobody typed the password",
    "computer.stage.heldElsewhere": "another program shows the seat; close it there first",
    "computer.stage.locked":
      "Windows does not let your account back into the seat. Sign the seat out and open it anew, or have an administrator add your account to the group Remote Desktop Users.",
    "computer.deaf.sound_server_missing":
      "Nothing can be heard here: this Linux has no sound server. For sound, install one and start the desktop again: sudo apt-get install -y pulseaudio pulseaudio-utils",
    "computer.deaf.sound_recorder_missing":
      "Nothing can be heard here: the program that records sound is missing. Install it and start the desktop again: sudo apt-get install -y pulseaudio-utils",
    "computer.unwalled": "Programs there can reach your files, as in a terminal.",
    "computer.shared": "One creature at a time can use it; the others are told who has it.",
    "computer.setUp": "Set up",
    "computer.setUpAgain": "Set up again",
    "computer.settingUp": "Being set up; this takes some minutes.",
    "computer.stage.step": "Step {now} of {of}.",
    "computer.stage.download": "Downloading {name}: {now} of {of} MB.",
    "computer.stage.words": "Downloading the component that reads text: {now} of {of} MB.",
    "computer.stage.unpack": "Unpacking {name}.",
    "computer.stage.android": "Android starts for the first time.",
    "computer.stage.debian": "Getting Debian.",
    "computer.stage.wsl": "Installing WSL.",
    "computer.stage.wslMissing":
      "WSL is not installed yet. Open a terminal as administrator, run wsl --install, restart Windows, then set it up here again.{why}",
    "computer.stage.wslRestart":
      "WSL is installed, but does not run yet. Restart Windows, then set it up here again.",
    "computer.stage.programs": "Installing programs.",
    "computer.failed": "Setting it up did not work: {detail}",
    "computer.clear": "Delete everything",
    "computer.clear.confirm":
      "Delete all desktops of this place with the files on them, and what was set up for it?",
    "computer.clear.confirm.open":
      "Close the programs creatures opened here and delete what was set up? Your files stay.",
    "computer.reason.image_missing": "Not set up yet; takes about {size} GB.",
    "computer.reason.driver_missing": "Not set up yet; takes about {size} GB.",
    "computer.reason.image_older":
      "It works, but newer parts are missing, such as better text recognition. Setting it up again takes about {size} GB; new desktops then have them.",
    "computer.reason.system_older":
      "It works, but newer parts are missing, such as better text recognition. Setting it up again adds them; desktops that run in WSL end first, and their files stay.",
    "computer.reason.runtime_missing":
      "It works, but creatures cannot read text there: Microsoft's Visual C++ runtime is missing. Install it from Microsoft, then start the session again.",
    "computer.runtime.get": "Get it from Microsoft",
    "computer.reason.words_missing":
      "It works, but creatures cannot read text there yet. Setting it up again adds that, about {size} GB.",
    "computer.reason.reader_missing":
      "It works, but creatures read text there badly or not at all. Setting it up downloads a component that reads it well, about {size} GB.",
    "computer.reason.no_driver": "There is no driver for this kind of processor.",
    "computer.reason.system_missing": "Not set up yet; takes about {size} GB.",
    "computer.reason.wsl_not_installed":
      "Not set up yet; takes about {size} GB. WSL is installed first: Windows asks for an administrator and may need a restart.",
    "computer.reason.docker_missing": "Docker is not installed.",
    "computer.reason.docker_not_running": "Docker is not running. Start it, then refresh.",
    "computer.reason.docker_windows_containers":
      "Docker is set to Windows containers; this needs Linux containers.",
    "computer.reason.wsl_missing": "This Windows has no WSL.",
    "computer.reason.not_linux": "Only on Linux.",
    "computer.reason.not_windows": "Only on Windows.",
    "computer.reason.not_macos": "Only on macOS.",
    "computer.reason.macos_older": "Needs macOS 13 or newer.",
    "computer.reason.no_desktop": "Nobody is signed in at the screen of this Mac.",
    "computer.reason.permissions_missing": "Nearly ready: macOS still has to allow it.",
    "computer.reason.programs_missing": "Something is still missing:",
    "computer.reason.hand_missing":
      "Does not work until it is set up. Setting it up downloads the component that moves the mouse, types and reads text there, about {size} GB.",
    "computer.reason.sdk_missing":
      "Not set up yet; takes about {size} GB, and 3 to 4 GB more for each phone. An Android SDK that is already here is used and left as it is.",
    "computer.reason.phone_missing":
      "Google's emulator is here. The first phone still has to be prepared; takes about {size} GB, and 3 to 4 GB more for each phone.",
    "computer.reason.no_emulator": "Google makes no Android emulator for this kind of computer.",
    "computer.licence.title": "Google's licence for the Android SDK",
    "computer.licence.why":
      "The emulator, adb and Android itself come from Google under these terms. They are downloaded once you accept.",
    "computer.licence.accept": "Accept and set up",
    "computer.new.title": "New desktops",
    "computer.new.hint": "For desktops made from now on.",
    "computer.new.network": "Internet",
    "computer.new.network.hint": "Programs on the desktop reach the network.",
    "computer.new.project_folder": "Project folder",
    "computer.new.project_folder.hint":
      "The working folder of the session is available on the desktop, and changes there change the real files.",
    "computer.desks.title": "Desktops that are kept",
    "computer.desks.hint": "A desktop keeps its programs and files until it is deleted.",
    "computer.desks.running": "running",
    "computer.desks.unknown": "session {id}",
    "computer.desks.confirm": "Delete this desktop with the files on it?",
  },
  "zh-TW": {
    "computer.stage.driver": "正在下載操作瀏覽器的元件：{now} / {of} MB。",
    "browser.title": "瀏覽器",
    "browser.hint":
      "生物可以開啟網站、閱讀、點擊和輸入。這是 KohakuTerrarium 自己的瀏覽器，不是你平常用的那個。",
    "browser.open": "生物可以用瀏覽器",
    "browser.open.hint":
      "對所有生物有效，正在執行的也是。個別生物可以在它的外掛「browser」裡另外設定。",
    "browser.open.missing": "還沒準備好，生物還不能用。請按下面的按鈕。",
    "browser.program": "瀏覽器程式",
    "browser.program.here": "{name} 已經準備好了。",
    "browser.program.system": "使用這台電腦上的 {name} 程式，跟你自己的分頁和登入分開。",
    "browser.program.none": "這裡還沒有瀏覽器。",
    "browser.program.driver": "這裡有 {name}，還缺操作它的元件，{size} MB。",
    "browser.program.notHere": "這種電腦沒有可用的瀏覽器。",
    "browser.program.starting": "正在開始。",
    "browser.program.failed": "沒有成功：{detail}。已經下載的部分會留著。",
    "browser.program.lacks": "Chromium 缺少系統程式庫。請管理員執行：{command}",
    "browser.program.oneApp":
      "生物在用 {name} 的時候，你自己的會打不開：點圖示沒反應，連結還可能跑到生物的瀏覽器裡。這是因為 macOS 把兩邊當成同一個 App，改用 Chromium 就沒這個問題。",
    "browser.program.newer": "有較新的版本。",
    "browser.program.update": "更新",
    "browser.program.goOn": "繼續",
    "browser.program.setUp": "安裝（{size} MB）",
    "browser.program.download": "下載 Chromium（{size} MB）",
    "browser.program.remove": "刪除 Chromium",
    "browser.logins": "網站的登入",
    "browser.logins.hint":
      "給需要帳號的網站用。在這裡登入一次，所有用瀏覽器的生物就都是登入狀態；登入資料留在這台電腦上，與你自己的瀏覽器分開。視窗會開在執行 KohakuTerrarium 的電腦上。網站有「保持登入」時請勾選。",
    "browser.logins.signIn": "開視窗登入",
    "browser.logins.here": "在這裡登入",
    "browser.logins.hereDone": "好了",
    "browser.logins.open": "視窗已經開啟。關閉之前，生物暫時不能用瀏覽器。",
    "browser.logins.done": "好了，關閉視窗",
    "browser.logins.signedIn": "已登入 {sites}。",
    "browser.logins.elsewhere":
      "在 {others} 裡的登入，在 {name} 裡不算數，請重新登入。舊的登入會留著，直到你清空。",
    "browser.program.otherPython":
      "KohakuTerrarium 更新後換了 Python 版本，操作 {name} 的元件要重新下載，{size} MB。",
    "browser.program.use": "使用的瀏覽器",
    "browser.logins.noScreen": "這台電腦沒有螢幕可以顯示視窗。",
    "browser.logins.empty": "清空",
    "browser.logins.empty.confirm": "要忘記所有登入，以及網站存在這裡的所有資料嗎？",
    "computer.places.title": "生物在哪裡工作",
    "computer.places.hint":
      "生物在這裡有螢幕，用滑鼠和鍵盤操作程式。開啟的地方所有生物都能用。開了好幾個時，平常用最先開的那個。",
    "computer.place.linux.docker.hint":
      "每隻生物在容器裡有自己的桌面，與你的檔案分開。需要 Docker。",
    "computer.place.linux.wsl.hint":
      "一樣的桌面但不需要 Docker，跑在專屬的小型 Linux 系統裡。你自己的 WSL 系統不會被動到。",
    "computer.place.linux.direct.hint": "在你的螢幕旁多一個看不見的螢幕，直接用那台電腦上的程式。",
    "computer.place.android.hint":
      "每隻生物在 Google 的模擬器裡有自己的手機，不會開視窗，與你的手機和檔案分開。手機上沒有專案資料夾。",
    "computer.place.windows.background.hint":
      "Windows 上推薦用這個。生物在你的視窗後面打開程式，你的滑鼠、鍵盤和正在用的視窗都不會被動到。",
    "computer.place.windows.seat.hint":
      "這台 Windows 的第二個桌面，有自己的滑鼠、鍵盤和前景視窗，適合 3D、繪圖和遊戲。它不會出現在你的螢幕上，可以在對話旁邊看。",
    "computer.place.macos.background.hint":
      "Mac 上建議用這個。生物會在你的視窗後面開程式。滑鼠、鍵盤和你正在用的視窗都還是你的。",
    "computer.mac.fact.tried":
      "新功能：由腳本在 macOS 15 和 26 的 Mac 上試過，還沒有人親自用過。有什麼不能用，請告訴我們。",
    "computer.mac.fact.programs":
      "點擊、打字、快速鍵和選單在大多數程式都能用。整個視窗都自己畫的程式（例如遊戲）可能會漏掉一些，用 Tk 做的程式則收不到點擊。",
    "computer.mac.fact.yours":
      "你要求時，生物才會用你的視窗；你在裡面工作時它會等。有你的視窗的程式，它絕不會結束。",
    "computer.mac.fact.sound":
      "macOS 14.2 以上，生物聽得到它開啟的程式播放的聲音。你也在用的程式，它聽不到。第一次使用時，macOS 可能會問你是否允許。",
    "computer.mac.fact.unsaved": "有內容還沒儲存的視窗，在對話停止後會留著，並問你。",
    "computer.mac.allow": "macOS 要你允許 {app}：在「系統設定」>「隱私權與安全性」裡有兩個開關。",
    "computer.mac.accessibility": "輔助使用",
    "computer.mac.accessibility.for": "用來點擊、按鍵和選單",
    "computer.mac.screen": "螢幕與系統錄音",
    "computer.mac.screen.for": "用來取得視窗的畫面",
    "computer.mac.on": "已允許",
    "computer.mac.off": "還沒允許",
    "computer.mac.open": "打開系統設定",
    "computer.mac.again":
      "開關已經打開，這裡還是寫「還沒允許」？在那份清單裡用 − 把 {app} 移除，再按一次按鈕。沒有簽章的 App 更新後，macOS 會忘記之前的允許。",
    "computer.experimental": "實驗功能",
    "computer.background.fact.programs":
      "由生物打開的 VS Code、Obsidian 這類程式可以完整操作。其他程式大多可以點擊和打字，Chrome 和 Edge 只能點擊。",
    "computer.background.fact.yours": "你開口時，生物才會用你的視窗；你在那裡操作時它會等。",
    "computer.background.fact.sound":
      "生物聽得到自己的程式播放的聲音，Microsoft Store 的應用程式也可以。你也在用的程式，它聽不到。",
    "computer.background.fact.unsaved": "對話停止時，有內容還沒儲存的程式會繼續開著。",
    "computer.seat.facts": "要先知道的事",
    "computer.seat.fact.account":
      "它沒有跟你隔離：用的是你的 Windows 帳號，生物碰得到你的檔案、你的程式和你登入過的網站。想要隔離的地方，請用 Linux 桌面。",
    "computer.seat.fact.administrator":
      "Windows 會要求一次系統管理員同意。Windows 家用版沒有這個功能。",
    "computer.seat.fact.password":
      "每次重新開機後和睡眠後，Windows 可能會要你輸入密碼，不是 PIN。KohakuTerrarium 看不到密碼。",
    "computer.seat.fact.one":
      "一台電腦只有一個座位。座位開著時，電腦不能重新開機或關機，要先把座位登出。",
    "computer.seat.fact.startup": "開機自動啟動的程式會在裡面再開一份，會多用記憶體。",
    "computer.seat.open": "開啟座位",
    "computer.seat.off": "關閉功能",
    "computer.seat.off.confirm":
      "要登出座位並關閉這個功能嗎？裡面沒儲存的東西會不見。Windows 會要求系統管理員同意。",
    "computer.seat.signOut": "登出座位",
    "computer.seat.signOut.confirm": "要結束座位和裡面所有的程式嗎？沒儲存的東西會不見。",
    "computer.seat.sound": "聽得到座位的聲音",
    "computer.seat.card":
      "{program} 跑在 {card} 上，比較強的是 {better}。生物已經知道怎麼改用那張顯示卡開啟。",
    "computer.reason.seat_off": "關著。開啟時會先要系統管理員同意，再來可能會問你的密碼。",
    "computer.reason.seat_closed": "沒有開。開啟時 Windows 可能會問你的密碼。",
    "computer.reason.windows_home": "Windows 家用版沒有第二個座位。",
    "computer.stage.administrator": "Windows 正在要求系統管理員同意。",
    "computer.stage.password":
      "正在開啟座位。如果 Windows 在這台電腦上問你的密碼，請輸入密碼，不是 PIN。",
    "computer.stage.clickFirst": "請先點一下 Windows 的密碼欄位，再輸入密碼，不是 PIN。",
    "computer.stage.refused": "系統管理員沒有同意",
    "computer.stage.notOpened": "密碼視窗被關掉了，或密碼不對",
    "computer.stage.noAnswer": "沒有人輸入密碼",
    "computer.stage.heldElsewhere": "另一個程式正在顯示這個座位，請先在那裡關掉",
    "computer.stage.locked":
      "Windows 不讓你的帳號回到這個座位。請登出座位再重新開啟，或請系統管理員把你的帳號加進 Remote Desktop Users 群組。",
    "computer.deaf.sound_server_missing":
      "這裡聽不到聲音：這台 Linux 沒有音效伺服器。要有聲音，請安裝後重新啟動桌面：sudo apt-get install -y pulseaudio pulseaudio-utils",
    "computer.deaf.sound_recorder_missing":
      "這裡聽不到聲音：缺少錄音用的程式。請安裝後重新啟動桌面：sudo apt-get install -y pulseaudio-utils",
    "computer.unwalled": "那裡的程式碰得到你的檔案，就像終端機一樣。",
    "computer.shared": "同一時間只有一隻生物能用，其他生物會知道現在是誰在用。",
    "computer.setUp": "安裝",
    "computer.setUpAgain": "重新安裝",
    "computer.settingUp": "安裝中，需要幾分鐘。",
    "computer.stage.step": "第 {now} 步，共 {of} 步。",
    "computer.stage.download": "正在下載 {name}：{now} / {of} MB。",
    "computer.stage.words": "正在下載讀文字的元件：{now} / {of} MB。",
    "computer.stage.unpack": "正在解壓縮 {name}。",
    "computer.stage.android": "正在第一次啟動 Android。",
    "computer.stage.debian": "正在取得 Debian。",
    "computer.stage.wsl": "正在安裝 WSL。",
    "computer.stage.wslMissing":
      "還沒有安裝 WSL。請用系統管理員身分開啟終端機，執行 wsl --install，重新開機後再回來按一次安裝。{why}",
    "computer.stage.wslRestart": "WSL 裝好了，但還不能用。請重新開機，再回來按一次安裝。",
    "computer.stage.programs": "正在安裝程式。",
    "computer.failed": "安裝沒成功：{detail}",
    "computer.clear": "全部刪除",
    "computer.clear.confirm": "要刪除這個地方的所有桌面和裡面的檔案，以及為它安裝的東西嗎？",
    "computer.clear.confirm.open":
      "要關閉生物在這裡打開的程式，並刪除安裝的東西嗎？你的檔案會留著。",
    "computer.reason.image_missing": "還沒安裝，約需 {size} GB。",
    "computer.reason.driver_missing": "還沒安裝，約需 {size} GB。",
    "computer.reason.image_older":
      "可以用，但少了較新的部分，例如更準的文字讀取。重新安裝約需 {size} GB，之後的新桌面就會有。",
    "computer.reason.system_older":
      "可以用，但少了較新的部分，例如更準的文字讀取。重新安裝就會補上；WSL 裡正在跑的桌面會先結束，檔案會留著。",
    "computer.reason.runtime_missing":
      "可以用，但生物在那裡讀不到文字：缺 Microsoft 的 Visual C++ 執行階段。請從 Microsoft 下載安裝，再重新啟動對話。",
    "computer.runtime.get": "到 Microsoft 下載",
    "computer.reason.words_missing":
      "可以用，但生物在那裡還讀不到文字。重新安裝就能讀，約需 {size} GB。",
    "computer.reason.reader_missing":
      "可以用，但生物在那裡讀文字讀得不準，或完全讀不到。按安裝就會下載讀得準的元件，約需 {size} GB。",
    "computer.reason.no_driver": "這種處理器沒有可用的驅動程式。",
    "computer.reason.system_missing": "還沒安裝，約需 {size} GB。",
    "computer.reason.wsl_not_installed":
      "還沒安裝，約需 {size} GB。會先安裝 WSL：Windows 會要求系統管理員同意，可能需要重新開機。",
    "computer.reason.docker_missing": "沒有安裝 Docker。",
    "computer.reason.docker_not_running": "Docker 沒有在執行。啟動後再重新整理。",
    "computer.reason.docker_windows_containers":
      "Docker 目前設為 Windows 容器，這裡需要 Linux 容器。",
    "computer.reason.wsl_missing": "這個 Windows 沒有 WSL。",
    "computer.reason.not_linux": "只能在 Linux 上使用。",
    "computer.reason.not_windows": "只能在 Windows 上使用。",
    "computer.reason.not_macos": "只能在 macOS 上用。",
    "computer.reason.macos_older": "需要 macOS 13 或更新的版本。",
    "computer.reason.no_desktop": "沒有人在這台 Mac 的螢幕前登入。",
    "computer.reason.permissions_missing": "快好了：還要讓 macOS 允許。",
    "computer.reason.programs_missing": "還缺東西：",
    "computer.reason.hand_missing":
      "安裝後才能用。按安裝會下載在那裡操作滑鼠、打字和讀文字的元件，約需 {size} GB。",
    "computer.reason.sdk_missing":
      "還沒安裝，約需 {size} GB，之後每支手機再加 3 到 4 GB。電腦上已有的 Android SDK 會直接拿來用，不會改動它。",
    "computer.reason.phone_missing":
      "Google 的模擬器已經有了，還要準備第一支手機，約需 {size} GB，之後每支手機再加 3 到 4 GB。",
    "computer.reason.no_emulator": "Google 沒有為這種電腦提供 Android 模擬器。",
    "computer.licence.title": "Google 的 Android SDK 授權條款",
    "computer.licence.why":
      "模擬器、adb 和 Android 本身由 Google 依這份條款提供，你同意後才會下載。",
    "computer.licence.accept": "同意並安裝",
    "computer.new.title": "新的桌面",
    "computer.new.hint": "從現在起建立的桌面適用。",
    "computer.new.network": "網路",
    "computer.new.network.hint": "桌面上的程式可以連網。",
    "computer.new.project_folder": "專案資料夾",
    "computer.new.project_folder.hint":
      "桌面上看得到對話的工作資料夾，在那裡改就是改到真正的檔案。",
    "computer.desks.title": "保留中的桌面",
    "computer.desks.hint": "桌面會一直保留裡面的程式和檔案，直到刪除為止。",
    "computer.desks.running": "執行中",
    "computer.desks.unknown": "對話 {id}",
    "computer.desks.confirm": "要刪除這個桌面和裡面的檔案嗎？",
  },
  "zh-CN": {
    "computer.stage.driver": "正在下载操作浏览器的组件：{now} / {of} MB。",
    "browser.title": "浏览器",
    "browser.hint":
      "生物可以打开网站、阅读、点击和输入。这是 KohakuTerrarium 自己的浏览器，不是你平常用的那个。",
    "browser.open": "生物可以用浏览器",
    "browser.open.hint":
      "对所有生物有效，正在运行的也是。个别生物可以在它的插件“browser”里另外设置。",
    "browser.open.missing": "还没准备好，生物暂时不能用。请点下面的按钮。",
    "browser.program": "浏览器程序",
    "browser.program.here": "{name} 已经准备好了。",
    "browser.program.system": "使用这台电脑上的 {name} 程序，跟你自己的标签页和登录分开。",
    "browser.program.none": "这里还没有浏览器。",
    "browser.program.driver": "这里有 {name}，还缺操作它的组件，{size} MB。",
    "browser.program.notHere": "这种电脑没有可用的浏览器。",
    "browser.program.starting": "正在开始。",
    "browser.program.failed": "未能完成：{detail}。已下载的部分会保留。",
    "browser.program.lacks": "Chromium 缺少系统库。请管理员运行：{command}",
    "browser.program.oneApp":
      "生物在用 {name} 的时候，你自己的会打不开：点图标没反应，链接还可能跑到生物的浏览器里。这是因为 macOS 把两边当成同一个应用，改用 Chromium 就没这个问题。",
    "browser.program.newer": "有较新的版本。",
    "browser.program.update": "更新",
    "browser.program.goOn": "继续",
    "browser.program.setUp": "安装（{size} MB）",
    "browser.program.download": "下载 Chromium（{size} MB）",
    "browser.program.remove": "删除 Chromium",
    "browser.logins": "网站的登录",
    "browser.logins.hint":
      "给需要账号的网站用。在这里登录一次，所有用浏览器的生物就都是登录状态；登录数据留在这台电脑上，与你自己的浏览器分开。窗口会开在运行 KohakuTerrarium 的电脑上。网站有“保持登录”时请勾选。",
    "browser.logins.signIn": "在窗口中登录",
    "browser.logins.here": "在这里登录",
    "browser.logins.hereDone": "好了",
    "browser.logins.open": "窗口已经打开。关闭之前，生物暂时不能用浏览器。",
    "browser.logins.done": "好了，关闭窗口",
    "browser.logins.signedIn": "已登录 {sites}。",
    "browser.logins.elsewhere":
      "在 {others} 里的登录，在 {name} 里不算数，请重新登录。旧的登录会保留，直到你清空。",
    "browser.program.otherPython":
      "KohakuTerrarium 更新后换了 Python 版本，操作 {name} 的组件要重新下载，{size} MB。",
    "browser.program.use": "使用的浏览器",
    "browser.logins.noScreen": "这台电脑没有屏幕可以显示窗口。",
    "browser.logins.empty": "清空",
    "browser.logins.empty.confirm": "要忘记所有登录，以及网站存在这里的所有数据吗？",
    "computer.places.title": "生物在哪里工作",
    "computer.places.hint":
      "生物在这些屏幕上用鼠标和键盘操作程序。开启的地方所有生物都能用。开了好几个时，默认用最先开的那个。",
    "computer.place.linux.docker.hint":
      "每只生物在容器里有自己的桌面，与你的文件分开。需要 Docker。",
    "computer.place.linux.wsl.hint":
      "一样的桌面但不需要 Docker，跑在专属的小型 Linux 系统里。你自己的 WSL 系统不会被动到。",
    "computer.place.linux.direct.hint": "在你的屏幕旁多一个看不见的屏幕，直接用那台电脑上的程序。",
    "computer.place.android.hint":
      "每只生物在 Google 的模拟器里有自己的手机，不会开窗口，与你的手机和文件分开。手机上没有项目文件夹。",
    "computer.place.windows.background.hint":
      "Windows 上推荐用这个。生物在你的窗口后面打开程序，你的鼠标、键盘和正在用的窗口都不会被动到。",
    "computer.place.windows.seat.hint":
      "这台 Windows 的第二个桌面，有自己的鼠标、键盘和前台窗口，适合 3D、绘图和游戏。它不会出现在你的屏幕上，可以在对话旁边看。",
    "computer.place.macos.background.hint":
      "Mac 上推荐用这个。生物会在你的窗口后面打开程序。鼠标、键盘和你正在用的窗口都还是你的。",
    "computer.mac.fact.tried":
      "新功能：由脚本在 macOS 15 和 26 的 Mac 上试过，还没有人亲自用过。有什么不能用，请告诉我们。",
    "computer.mac.fact.programs":
      "点击、打字、快捷键和菜单在大多数程序里都能用。整个窗口都自己绘制的程序（例如游戏）可能会漏掉一些，用 Tk 做的程序则收不到点击。",
    "computer.mac.fact.yours":
      "你要求时，生物才会用你的窗口；你在里面工作时它会等。有你的窗口的程序，它绝不会退出。",
    "computer.mac.fact.sound":
      "macOS 14.2 及以上，生物听得到它打开的程序播放的声音。你也在用的程序，它听不到。第一次使用时，macOS 可能会问你是否允许。",
    "computer.mac.fact.unsaved": "有内容还没保存的窗口，在对话停止后会留着，并且问你。",
    "computer.mac.allow": "macOS 要你允许 {app}：在“系统设置”>“隐私与安全性”里有两个开关。",
    "computer.mac.accessibility": "辅助功能",
    "computer.mac.accessibility.for": "用来点击、按键和菜单",
    "computer.mac.screen": "录屏与系统录音",
    "computer.mac.screen.for": "用来获取窗口的画面",
    "computer.mac.on": "已允许",
    "computer.mac.off": "还没允许",
    "computer.mac.open": "打开系统设置",
    "computer.mac.again":
      "开关已经打开，这里还是写着“还没允许”？在那份列表里用 − 把 {app} 移除，再点一次按钮。没有签名的应用更新后，macOS 会忘记之前的允许。",
    "computer.experimental": "实验功能",
    "computer.background.fact.programs":
      "由生物打开的 VS Code、Obsidian 这类程序可以完整操作。其他程序大多可以点击和打字，Chrome 和 Edge 只能点击。",
    "computer.background.fact.yours": "你开口时，生物才会用你的窗口；你在那里操作时它会等。",
    "computer.background.fact.sound":
      "生物听得到自己的程序播放的声音，Microsoft Store 的应用也可以。你也在用的程序，它听不到。",
    "computer.background.fact.unsaved": "对话停止时，有内容还没保存的程序会继续开着。",
    "computer.seat.facts": "需要知道的事",
    "computer.seat.fact.account":
      "它没有与你隔离：用的是你的 Windows 账号，生物能访问你的文件、你的程序和你登录过的网站。想要隔离的地方，请用 Linux 桌面。",
    "computer.seat.fact.administrator":
      "Windows 会要求一次管理员同意。Windows 家庭版没有这个功能。",
    "computer.seat.fact.password":
      "每次重启后和睡眠后，Windows 可能会要你输入密码，不是 PIN。KohakuTerrarium 看不到密码。",
    "computer.seat.fact.one":
      "一台电脑只有一个座位。座位开着时，电脑不能重启或关机，要先把座位注销。",
    "computer.seat.fact.startup": "开机自动启动的程序会在里面再开一份，会多用内存。",
    "computer.seat.open": "打开座位",
    "computer.seat.off": "关闭功能",
    "computer.seat.off.confirm":
      "要注销座位并关闭这个功能吗？里面没保存的东西会丢失。Windows 会要求管理员同意。",
    "computer.seat.signOut": "注销座位",
    "computer.seat.signOut.confirm": "要结束座位和里面所有的程序吗？没保存的东西会丢失。",
    "computer.seat.sound": "听得到座位的声音",
    "computer.seat.card":
      "{program} 跑在 {card} 上，更强的是 {better}。生物已经知道怎么改用那块显卡打开。",
    "computer.reason.seat_off": "关着。打开时会先要管理员同意，然后可能会问你的密码。",
    "computer.reason.seat_closed": "没有打开。打开时 Windows 可能会问你的密码。",
    "computer.reason.windows_home": "Windows 家庭版没有第二个座位。",
    "computer.stage.administrator": "Windows 正在要求管理员同意。",
    "computer.stage.password":
      "正在打开座位。如果 Windows 在这台电脑上问你的密码，请输入密码，不是 PIN。",
    "computer.stage.clickFirst": "请先点一下 Windows 的密码框，再输入密码，不是 PIN。",
    "computer.stage.refused": "管理员没有同意",
    "computer.stage.notOpened": "密码窗口被关掉了，或密码不对",
    "computer.stage.noAnswer": "没有人输入密码",
    "computer.stage.heldElsewhere": "另一个程序正在显示这个座位，请先在那里关掉",
    "computer.stage.locked":
      "Windows 不让你的账号回到这个座位。请注销座位再重新打开，或请管理员把你的账号加进 Remote Desktop Users 组。",
    "computer.deaf.sound_server_missing":
      "这里听不到声音：这台 Linux 没有音频服务器。要有声音，请安装后重新启动桌面：sudo apt-get install -y pulseaudio pulseaudio-utils",
    "computer.deaf.sound_recorder_missing":
      "这里听不到声音：缺少录音用的程序。请安装后重新启动桌面：sudo apt-get install -y pulseaudio-utils",
    "computer.unwalled": "那里的程序能访问你的文件，就像终端一样。",
    "computer.shared": "同一时间只有一只生物能用，其他生物会知道现在是谁在用。",
    "computer.setUp": "安装",
    "computer.setUpAgain": "重新安装",
    "computer.settingUp": "安装中，需要几分钟。",
    "computer.stage.step": "第 {now} 步，共 {of} 步。",
    "computer.stage.download": "正在下载 {name}：{now} / {of} MB。",
    "computer.stage.words": "正在下载文字识别组件：{now} / {of} MB。",
    "computer.stage.unpack": "正在解压 {name}。",
    "computer.stage.android": "正在第一次启动 Android。",
    "computer.stage.debian": "正在获取 Debian。",
    "computer.stage.wsl": "正在安装 WSL。",
    "computer.stage.wslMissing":
      "还没有安装 WSL。请以管理员身份打开终端，运行 wsl --install，重启电脑后再回来点一次安装。{why}",
    "computer.stage.wslRestart": "WSL 装好了，但还不能用。请重启电脑，再回来点一次安装。",
    "computer.stage.programs": "正在安装程序。",
    "computer.failed": "安装失败：{detail}",
    "computer.clear": "全部删除",
    "computer.clear.confirm": "要删除这个地方的所有桌面和里面的文件，以及为它安装的东西吗？",
    "computer.clear.confirm.open":
      "要关闭生物在这里打开的程序，并删除安装的东西吗？你的文件会留着。",
    "computer.reason.image_missing": "还没安装，约需 {size} GB。",
    "computer.reason.driver_missing": "还没安装，约需 {size} GB。",
    "computer.reason.image_older":
      "可以用，但缺少较新的部分，例如更准的文字识别。重新安装约需 {size} GB，之后新建的桌面就会包含。",
    "computer.reason.system_older":
      "可以用，但缺少较新的部分，例如更准的文字识别。重新安装即可补上；WSL 里正在运行的桌面会先关闭，文件会保留。",
    "computer.reason.runtime_missing":
      "可以用，但生物在那里读不到文字：缺少 Microsoft 的 Visual C++ 运行库。请从 Microsoft 下载安装，再重新开一个对话。",
    "computer.runtime.get": "到 Microsoft 下载",
    "computer.reason.words_missing":
      "可以用，但生物在那里还读不到文字。重新安装就能读，约需 {size} GB。",
    "computer.reason.reader_missing":
      "可以用，但生物在那里识别文字不准，或完全识别不到。点“安装”会下载更准的识别组件，约需 {size} GB。",
    "computer.reason.no_driver": "这种处理器没有可用的驱动程序。",
    "computer.reason.system_missing": "还没安装，约需 {size} GB。",
    "computer.reason.wsl_not_installed":
      "还没安装，约需 {size} GB。会先安装 WSL：Windows 会要求管理员同意，可能需要重启。",
    "computer.reason.docker_missing": "没有安装 Docker。",
    "computer.reason.docker_not_running": "Docker 没有在运行。启动后再刷新。",
    "computer.reason.docker_windows_containers":
      "Docker 目前设为 Windows 容器，这里需要 Linux 容器。",
    "computer.reason.wsl_missing": "这个 Windows 没有 WSL。",
    "computer.reason.not_linux": "只能在 Linux 上使用。",
    "computer.reason.not_windows": "只能在 Windows 上使用。",
    "computer.reason.not_macos": "只能在 macOS 上用。",
    "computer.reason.macos_older": "需要 macOS 13 或更新的版本。",
    "computer.reason.no_desktop": "没有人在这台 Mac 的屏幕前登录。",
    "computer.reason.permissions_missing": "快好了：还要让 macOS 允许。",
    "computer.reason.programs_missing": "还缺东西：",
    "computer.reason.hand_missing":
      "安装后才能用。点“安装”会下载用于在那里操作鼠标、打字和识别文字的组件，约需 {size} GB。",
    "computer.reason.sdk_missing":
      "还没安装，约需 {size} GB，之后每部手机再加 3 到 4 GB。电脑上已有的 Android SDK 会直接拿来用，不会改动它。",
    "computer.reason.phone_missing":
      "Google 的模拟器已经有了，还要准备第一部手机，约需 {size} GB，之后每部手机再加 3 到 4 GB。",
    "computer.reason.no_emulator": "Google 没有为这种电脑提供 Android 模拟器。",
    "computer.licence.title": "Google 的 Android SDK 许可条款",
    "computer.licence.why":
      "模拟器、adb 和 Android 本身由 Google 按这份条款提供，你同意后才会下载。",
    "computer.licence.accept": "同意并安装",
    "computer.new.title": "新的桌面",
    "computer.new.hint": "从现在起创建的桌面适用。",
    "computer.new.network": "网络",
    "computer.new.network.hint": "桌面上的程序可以联网。",
    "computer.new.project_folder": "项目文件夹",
    "computer.new.project_folder.hint": "桌面上能看到对话的工作目录，在那里修改会直接改到原文件。",
    "computer.desks.title": "保留中的桌面",
    "computer.desks.hint": "桌面会一直保留里面的程序和文件，直到删除为止。",
    "computer.desks.running": "运行中",
    "computer.desks.unknown": "对话 {id}",
    "computer.desks.confirm": "要删除这个桌面和里面的文件吗？",
  },
  ja: {
    "computer.stage.driver": "ブラウザーを動かす部品をダウンロードしています：{now} / {of} MB。",
    "browser.title": "ブラウザー",
    "browser.hint":
      "クリーチャーがウェブサイトを開き、読み、クリックし、入力します。KohakuTerrarium 専用のブラウザーで、あなたが使っているものとは別です。",
    "browser.open": "クリーチャーがブラウザーを使う",
    "browser.open.hint":
      "実行中のものも含め、すべてのクリーチャーに適用されます。個別の設定はそのクリーチャーのプラグイン「browser」で変えられます。",
    "browser.open.missing":
      "まだ準備ができていないため、クリーチャーは使えません。下のボタンを押してください。",
    "browser.program": "ブラウザーのプログラム",
    "browser.program.here": "{name} の準備ができています。",
    "browser.program.system":
      "このコンピューターの {name} を使います。あなたのタブやログインとは別です。",
    "browser.program.none": "まだブラウザーがありません。",
    "browser.program.driver": "{name} があります。動かす部品がまだありません（{size} MB）。",
    "browser.program.notHere": "この種類のコンピューターで使えるブラウザーはありません。",
    "browser.program.starting": "開始しています。",
    "browser.program.failed":
      "うまくいきませんでした：{detail}。ダウンロード済みの分は残っています。",
    "browser.program.lacks":
      "Chromium に必要なシステムライブラリがありません。管理者が次を実行してください：{command}",
    "browser.program.oneApp":
      "クリーチャーが使っている間、自分の {name} は開きません。macOS が両方を同じアプリとみなすため、アイコンを押しても反応せず、リンクがクリーチャーのブラウザーで開くことがあります。Chromium ならこの問題はありません。",
    "browser.program.newer": "新しいバージョンがあります。",
    "browser.program.update": "更新",
    "browser.program.goOn": "続ける",
    "browser.program.setUp": "インストール（{size} MB）",
    "browser.program.download": "Chromium をダウンロード（{size} MB）",
    "browser.program.remove": "Chromium を削除",
    "browser.logins": "サイトへのログイン",
    "browser.logins.hint":
      "アカウントが必要なサイトのためのものです。ここで一度ログインすると、ブラウザーを使うすべてのクリーチャーがログイン済みになります。ログイン情報は、普段のブラウザーとは別にこのコンピューターに保存されます。ウィンドウは KohakuTerrarium が動いているコンピューターで開きます。サイトに「ログインしたままにする」があれば選んでください。",
    "browser.logins.signIn": "ウィンドウでログイン",
    "browser.logins.here": "ここでログイン",
    "browser.logins.hereDone": "完了",
    "browser.logins.open":
      "ウィンドウが開いています。閉じるまで、クリーチャーはブラウザーを使えません。",
    "browser.logins.done": "完了、ウィンドウを閉じる",
    "browser.logins.signedIn": "{sites} にログインしました。",
    "browser.logins.elsewhere":
      "{others} でのログインは {name} では使えません。もう一度ログインしてください。前のログインは空にするまで残ります。",
    "browser.program.otherPython":
      "KohakuTerrarium の更新で Python のバージョンが変わりました。{name} を動かす部品をもう一度ダウンロードしてください（{size} MB）。",
    "browser.program.use": "使うブラウザー",
    "browser.logins.noScreen": "このコンピューターにはウィンドウを表示する画面がありません。",
    "browser.logins.empty": "空にする",
    "browser.logins.empty.confirm":
      "すべてのログインと、サイトがここに保存したデータを消しますか？",
    "computer.places.title": "クリーチャーが作業する場所",
    "computer.places.hint":
      "クリーチャーがマウスとキーボードでプログラムを使う画面です。オンの場所はすべてのクリーチャーが使えます。複数ある場合は、最初にオンにした場所が普段使われます。",
    "computer.place.linux.docker.hint":
      "クリーチャーごとにコンテナ内のデスクトップを用意し、あなたのファイルとは分けます。Docker が必要です。",
    "computer.place.linux.wsl.hint":
      "同じデスクトップを Docker なしで、専用の小さな Linux システムで動かします。あなたの WSL システムには触れません。",
    "computer.place.linux.direct.hint":
      "あなたの画面とは別の見えない画面で、そのコンピューターのプログラムを使います。",
    "computer.place.android.hint":
      "クリーチャーごとに、Google のエミュレーターの中に専用のスマートフォンを用意します。ウィンドウは開かず、あなたのスマートフォンやファイルとは分かれています。プロジェクトフォルダーは入りません。",
    "computer.place.windows.background.hint":
      "Windows ではこれがおすすめです。クリーチャーがあなたのウィンドウの後ろでプログラムを開きます。あなたのマウス、キーボード、使用中のウィンドウには触れません。",
    "computer.place.windows.seat.hint":
      "この Windows の 2 つ目のデスクトップです。専用のマウス、キーボード、前面ウィンドウがあり、3D、お絵描き、ゲームに向いています。あなたのモニターには出ません。会話の横で見られます。",
    "computer.place.macos.background.hint":
      "Mac ではこれがおすすめです。クリーチャーはあなたのウインドウの後ろでプログラムを開きます。マウス、キーボード、使用中のウインドウはあなたのもののままです。",
    "computer.mac.fact.tried":
      "新しい機能です。macOS 15 と 26 の Mac でスクリプトが試しましたが、人はまだ使っていません。動かないことがあれば知らせてください。",
    "computer.mac.fact.programs":
      "クリック、入力、ショートカット、メニューはほとんどのプログラムで使えます。ゲームなど画面全体を自分で描くプログラムでは届かないことがあり、Tk で作られたプログラムはクリックを受け取りません。",
    "computer.mac.fact.yours":
      "あなたが頼んだときだけあなたのウインドウを使い、あなたが作業している間は待ちます。あなたのウインドウがあるプログラムを終了することはありません。",
    "computer.mac.fact.sound":
      "macOS 14.2 以降では、クリーチャーに自分で開いたプログラムの音が聞こえます。あなたも使っているプログラムの音は聞こえません。最初に macOS が許可を求めることがあります。",
    "computer.mac.fact.unsaved":
      "保存していない内容があるウインドウは、セッションが止まっても開いたままになり、あなたに確認します。",
    "computer.mac.allow":
      "macOS で {app} を許可する必要があります。「システム設定」>「プライバシーとセキュリティ」にスイッチが 2 つあります。",
    "computer.mac.accessibility": "アクセシビリティ",
    "computer.mac.accessibility.for": "クリック、キー、メニューのため",
    "computer.mac.screen": "画面収録とシステムオーディオ録音",
    "computer.mac.screen.for": "ウインドウの画像のため",
    "computer.mac.on": "許可済み",
    "computer.mac.off": "まだ許可されていません",
    "computer.mac.open": "システム設定を開く",
    "computer.mac.again":
      "スイッチがオンなのに「まだ許可されていません」と出るときは、そのリストから − で {app} を外し、もう一度ボタンを押してください。署名のないアプリを更新すると、macOS は許可を忘れます。",
    "computer.experimental": "実験的機能",
    "computer.background.fact.programs":
      "クリーチャーが開いた VS Code や Obsidian のようなプログラムはすべて操作できます。ほかのほとんどではクリックと文字入力が、Chrome と Edge ではクリックだけができます。",
    "computer.background.fact.yours":
      "クリーチャーがあなたのウィンドウを使うのは頼まれたときで、あなたが操作している間は待ちます。",
    "computer.background.fact.sound":
      "クリーチャーには自分のプログラムの音が聞こえます。Microsoft Store のアプリも同じです。あなたも使っているプログラムの音は聞こえません。",
    "computer.background.fact.unsaved":
      "セッションが止まっても、未保存の内容があるプログラムは開いたままです。",
    "computer.seat.facts": "知っておくこと",
    "computer.seat.fact.account":
      "隔離された環境ではありません。あなたの Windows アカウントで動くため、クリーチャーはファイル、プログラム、ログイン済みのサイトに触れられます。隔離したいときは Linux デスクトップを使ってください。",
    "computer.seat.fact.administrator":
      "Windows が管理者の許可を一度だけ求めます。Windows Home では使えません。",
    "computer.seat.fact.password":
      "再起動やスリープのあと、Windows がパスワード（PIN ではありません）を求めることがあります。KohakuTerrarium がパスワードを見ることはありません。",
    "computer.seat.fact.one":
      "席は 1 台に 1 つです。開いている間はコンピューターを再起動もシャットダウンもできません。先に席からログアウトしてください。",
    "computer.seat.fact.startup":
      "Windows と一緒に起動するプログラムは席の中でも起動し、その分メモリを使います。",
    "computer.seat.open": "席を開く",
    "computer.seat.off": "機能をオフにする",
    "computer.seat.off.confirm":
      "席からログアウトして機能をオフにしますか？保存していないものは失われます。Windows が管理者の許可を求めます。",
    "computer.seat.signOut": "席からログアウト",
    "computer.seat.signOut.confirm":
      "席と中のすべてのプログラムを終了しますか？保存していないものは失われます。",
    "computer.seat.sound": "席の音を聞く",
    "computer.seat.card":
      "{program} は {card} で動いています。より強力なのは {better} です。そちらで起動する方法はクリーチャーに伝えてあります。",
    "computer.reason.seat_off":
      "オフです。開くと管理者の許可を求められ、続いてパスワードを求められることがあります。",
    "computer.reason.seat_closed":
      "開いていません。開くと Windows のパスワードを求められることがあります。",
    "computer.reason.windows_home": "Windows Home には 2 つ目の席がありません。",
    "computer.stage.administrator": "Windows が管理者の許可を求めています。",
    "computer.stage.password":
      "席を開いています。このコンピューターで Windows がパスワードを尋ねたら、PIN ではなくパスワードを入力してください。",
    "computer.stage.clickFirst":
      "先に Windows のパスワード欄をクリックしてから、PIN ではなくパスワードを入力してください。",
    "computer.stage.refused": "管理者の許可が得られませんでした",
    "computer.stage.notOpened": "パスワードの画面が閉じられたか、パスワードが違います",
    "computer.stage.noAnswer": "パスワードが入力されませんでした",
    "computer.stage.heldElsewhere":
      "別のプログラムがこの席を表示しています。先にそちらを閉じてください",
    "computer.stage.locked":
      "Windows がこのアカウントを席に戻しません。席からログアウトして開き直すか、管理者にアカウントを Remote Desktop Users グループへ追加してもらってください。",
    "computer.deaf.sound_server_missing":
      "ここでは音が聞こえません。この Linux にサウンドサーバーがないためです。音を出すには、インストールしてからデスクトップを起動し直してください：sudo apt-get install -y pulseaudio pulseaudio-utils",
    "computer.deaf.sound_recorder_missing":
      "ここでは音が聞こえません。録音用のプログラムがないためです。インストールしてからデスクトップを起動し直してください：sudo apt-get install -y pulseaudio-utils",
    "computer.unwalled":
      "そこのプログラムは、ターミナルと同じようにあなたのファイルにアクセスできます。",
    "computer.shared":
      "同時に使えるのは 1 体だけです。ほかのクリーチャーには、誰が使用中かが伝わります。",
    "computer.setUp": "準備する",
    "computer.setUpAgain": "もう一度準備する",
    "computer.settingUp": "準備中です。数分かかります。",
    "computer.stage.step": "{of} 段階中の {now} 段階目です。",
    "computer.stage.download": "{name} をダウンロード中：{now} / {of} MB。",
    "computer.stage.words": "文字を読むための部品をダウンロード中：{now} / {of} MB。",
    "computer.stage.unpack": "{name} を展開中です。",
    "computer.stage.android": "Android を初めて起動しています。",
    "computer.stage.debian": "Debian を取得しています。",
    "computer.stage.wsl": "WSL をインストールしています。",
    "computer.stage.wslMissing":
      "WSL がまだインストールされていません。ターミナルを管理者として開いて wsl --install を実行し、Windows を再起動してから、ここでもう一度準備してください。{why}",
    "computer.stage.wslRestart":
      "WSL はインストールされましたが、まだ動きません。Windows を再起動してから、ここでもう一度準備してください。",
    "computer.stage.programs": "プログラムをインストールしています。",
    "computer.failed": "準備できませんでした：{detail}",
    "computer.clear": "すべて削除",
    "computer.clear.confirm":
      "この場所のすべてのデスクトップとその中のファイル、準備したものを削除しますか？",
    "computer.clear.confirm.open":
      "クリーチャーがここで開いたプログラムを閉じ、インストールしたものを削除しますか？あなたのファイルは残ります。",
    "computer.reason.image_missing": "まだ準備されていません。約 {size} GB 必要です。",
    "computer.reason.driver_missing": "まだ準備されていません。約 {size} GB 必要です。",
    "computer.reason.image_older":
      "使えますが、文字をより正確に読む機能など、新しい部分がまだありません。もう一度準備すると約 {size} GB 使い、新しいデスクトップで使えるようになります。",
    "computer.reason.system_older":
      "使えますが、文字をより正確に読む機能など、新しい部分がまだありません。もう一度準備すると追加されます。WSL で動いているデスクトップは先に終了しますが、ファイルは残ります。",
    "computer.reason.runtime_missing":
      "使えますが、クリーチャーはそこの文字を読めません。Microsoft の Visual C++ ランタイムがないためです。Microsoft から入手してインストールし、セッションを始め直してください。",
    "computer.runtime.get": "Microsoft から入手",
    "computer.reason.words_missing":
      "使えますが、クリーチャーはそこの文字をまだ読めません。もう一度準備すると読めるようになります。約 {size} GB 必要です。",
    "computer.reason.reader_missing":
      "使えますが、クリーチャーはそこの文字を正しく読めないか、まったく読めません。準備すると、正しく読むための部品が追加されます。約 {size} GB 必要です。",
    "computer.reason.no_driver": "この種類のプロセッサーに対応するドライバーがありません。",
    "computer.reason.system_missing": "まだ準備されていません。約 {size} GB 必要です。",
    "computer.reason.wsl_not_installed":
      "まだ準備されていません。約 {size} GB 必要です。先に WSL をインストールします。Windows が管理者の許可を求め、再起動が必要な場合があります。",
    "computer.reason.docker_missing": "Docker がインストールされていません。",
    "computer.reason.docker_not_running":
      "Docker が動いていません。起動してから再読み込みしてください。",
    "computer.reason.docker_windows_containers":
      "Docker が Windows コンテナになっています。Linux コンテナが必要です。",
    "computer.reason.wsl_missing": "この Windows には WSL がありません。",
    "computer.reason.not_linux": "Linux でのみ使えます。",
    "computer.reason.not_windows": "Windows でのみ使えます。",
    "computer.reason.not_macos": "macOS でのみ使えます。",
    "computer.reason.macos_older": "macOS 13 以降が必要です。",
    "computer.reason.no_desktop": "この Mac の画面にログインしている人がいません。",
    "computer.reason.permissions_missing": "あと少しです。macOS の許可が必要です。",
    "computer.reason.programs_missing": "まだ足りないものがあります：",
    "computer.reason.hand_missing":
      "準備するまで使えません。準備すると、そこでマウスを動かし、文字を入力し、文字を読むための部品が追加されます。約 {size} GB 必要です。",
    "computer.reason.sdk_missing":
      "まだ準備されていません。約 {size} GB、さらにスマートフォンごとに 3〜4 GB 必要です。すでにある Android SDK はそのまま使い、変更しません。",
    "computer.reason.phone_missing":
      "Google のエミュレーターはあります。最初のスマートフォンの準備がまだです。約 {size} GB、さらにスマートフォンごとに 3〜4 GB 必要です。",
    "computer.reason.no_emulator":
      "この種類のコンピューター向けの Android エミュレーターは Google から提供されていません。",
    "computer.licence.title": "Google の Android SDK ライセンス",
    "computer.licence.why":
      "エミュレーター、adb、Android 本体は、この条件で Google から提供されます。同意するとダウンロードが始まります。",
    "computer.licence.accept": "同意して準備する",
    "computer.new.title": "新しいデスクトップ",
    "computer.new.hint": "これから作られるデスクトップに適用されます。",
    "computer.new.network": "インターネット",
    "computer.new.network.hint": "デスクトップのプログラムがネットワークにつながります。",
    "computer.new.project_folder": "プロジェクトフォルダー",
    "computer.new.project_folder.hint":
      "セッションの作業フォルダーがデスクトップにあり、そこでの変更は実際に反映されます。",
    "computer.desks.title": "残っているデスクトップ",
    "computer.desks.hint": "デスクトップは削除するまでプログラムとファイルを保ちます。",
    "computer.desks.running": "動作中",
    "computer.desks.unknown": "セッション {id}",
    "computer.desks.confirm": "このデスクトップと中のファイルを削除しますか？",
  },
  ko: {
    "computer.stage.driver": "브라우저를 제어하는 구성 요소를 내려받는 중: {now} / {of} MB.",
    "browser.title": "브라우저",
    "browser.hint":
      "크리처가 웹사이트를 열어 읽고, 클릭하고, 입력합니다. KohakuTerrarium 전용 브라우저이며 평소에 쓰는 브라우저가 아닙니다.",
    "browser.open": "크리처가 브라우저를 사용",
    "browser.open.hint":
      "실행 중인 크리처를 포함해 모두에게 적용됩니다. 크리처마다 플러그인 “browser”에서 다르게 정할 수 있습니다.",
    "browser.open.missing": "아직 준비되지 않아 크리처가 쓸 수 없습니다. 아래 버튼을 누르세요.",
    "browser.program": "브라우저 프로그램",
    "browser.program.here": "{name} 준비됨.",
    "browser.program.system": "이 컴퓨터의 {name} 프로그램을 쓰며, 내 탭과 로그인과는 분리됩니다.",
    "browser.program.none": "아직 브라우저가 없습니다.",
    "browser.program.driver":
      "{name}이(가) 있습니다. 브라우저를 제어하는 구성 요소가 아직 없습니다({size} MB).",
    "browser.program.notHere": "이 종류의 컴퓨터에서 쓸 수 있는 브라우저가 없습니다.",
    "browser.program.starting": "시작하는 중입니다.",
    "browser.program.failed": "실패했습니다: {detail}. 받은 부분은 남아 있습니다.",
    "browser.program.lacks":
      "Chromium에 필요한 시스템 라이브러리가 없습니다. 관리자가 다음 명령으로 설치할 수 있습니다: {command}",
    "browser.program.oneApp":
      "크리처가 쓰는 동안 내 {name}은(는) 열리지 않습니다. macOS가 둘을 같은 앱으로 보기 때문에 아이콘을 눌러도 반응이 없고, 링크가 크리처의 브라우저에서 열릴 수 있습니다. Chromium에서는 이런 일이 없습니다.",
    "browser.program.newer": "새 버전이 있습니다.",
    "browser.program.update": "업데이트",
    "browser.program.goOn": "계속",
    "browser.program.setUp": "설치({size} MB)",
    "browser.program.download": "Chromium 다운로드({size} MB)",
    "browser.program.remove": "Chromium 삭제",
    "browser.logins": "웹사이트 로그인",
    "browser.logins.hint":
      "계정이 필요한 웹사이트를 위한 것입니다. 여기서 한 번 로그인하면 브라우저를 쓰는 모든 크리처가 로그인된 상태가 됩니다. 정보는 평소에 쓰는 브라우저와 별도로 이 컴퓨터에 남습니다. 창은 KohakuTerrarium이 실행되는 컴퓨터에서 열립니다. 사이트에 “로그인 상태 유지”가 있으면 선택하세요.",
    "browser.logins.signIn": "창에서 로그인",
    "browser.logins.here": "여기에서 로그인",
    "browser.logins.hereDone": "완료",
    "browser.logins.open": "창이 열려 있습니다. 닫을 때까지 크리처는 브라우저를 쓸 수 없습니다.",
    "browser.logins.done": "완료, 창 닫기",
    "browser.logins.signedIn": "{sites}에 로그인했습니다.",
    "browser.logins.elsewhere":
      "{others}에서 한 로그인은 {name}에서 쓸 수 없으니 다시 로그인하세요. 이전 로그인은 비울 때까지 남아 있습니다.",
    "browser.program.otherPython":
      "KohakuTerrarium 업데이트로 Python 버전이 바뀌었습니다. {name}을(를) 제어하는 구성 요소를 다시 받아야 합니다({size} MB).",
    "browser.program.use": "사용할 브라우저",
    "browser.logins.noScreen": "이 컴퓨터에는 창을 띄울 화면이 없습니다.",
    "browser.logins.empty": "비우기",
    "browser.logins.empty.confirm": "모든 로그인과 웹사이트가 여기에 저장한 데이터를 지울까요?",
    "computer.places.title": "크리처가 작업하는 곳",
    "computer.places.hint":
      "크리처가 마우스와 키보드로 프로그램을 쓰는 화면입니다. 켜진 곳은 모든 크리처가 쓸 수 있습니다. 여러 곳이면 가장 먼저 켠 곳을 평소에 씁니다.",
    "computer.place.linux.docker.hint":
      "크리처마다 컨테이너 안에 데스크톱을 두고 내 파일과 분리합니다. Docker가 필요합니다.",
    "computer.place.linux.wsl.hint":
      "같은 데스크톱을 Docker 없이 전용의 작은 Linux 시스템에서 실행합니다. 내 WSL 시스템은 건드리지 않습니다.",
    "computer.place.linux.direct.hint":
      "내 화면 옆의 보이지 않는 화면에서 그 컴퓨터의 프로그램을 씁니다.",
    "computer.place.android.hint":
      "크리처마다 Google 에뮬레이터 안에 전용 휴대폰이 생깁니다. 창은 열리지 않으며 내 휴대폰이나 파일과 분리됩니다. 프로젝트 폴더는 들어 있지 않습니다.",
    "computer.place.windows.background.hint":
      "Windows에서는 이것을 권장합니다. 크리처가 내 창 뒤에서 프로그램을 엽니다. 내 마우스, 키보드, 사용 중인 창은 건드리지 않습니다.",
    "computer.place.windows.seat.hint":
      "이 Windows의 두 번째 데스크톱입니다. 마우스, 키보드, 앞쪽 창이 따로 있어 3D, 그림, 게임에 알맞습니다. 내 모니터에는 보이지 않으며 대화 옆에서 볼 수 있습니다.",
    "computer.place.macos.background.hint":
      "Mac에서는 이것을 권장합니다. 크리처는 내 창 뒤에서 프로그램을 엽니다. 마우스와 키보드, 쓰고 있는 창은 그대로 내 것입니다.",
    "computer.mac.fact.tried":
      "새 기능입니다. macOS 15와 26의 Mac에서 스크립트로 시험했고, 아직 사람이 써 보지는 않았습니다. 안 되는 것이 있으면 알려 주세요.",
    "computer.mac.fact.programs":
      "클릭, 입력, 단축키, 메뉴는 대부분의 프로그램에서 됩니다. 게임처럼 창 전체를 직접 그리는 프로그램은 일부를 놓칠 수 있고, Tk로 만든 프로그램은 클릭을 받지 않습니다.",
    "computer.mac.fact.yours":
      "부탁할 때만 내 창을 쓰고, 내가 그 안에서 일하는 동안은 기다립니다. 내 창이 있는 프로그램은 절대 종료하지 않습니다.",
    "computer.mac.fact.sound":
      "macOS 14.2부터 크리처는 자기가 연 프로그램의 소리를 듣습니다. 사용자도 쓰는 프로그램의 소리는 듣지 못합니다. 처음에 macOS가 허용할지 물을 수 있습니다.",
    "computer.mac.fact.unsaved":
      "저장하지 않은 내용이 있는 창은 세션이 멈춘 뒤에도 열려 있고, 어떻게 할지 묻습니다.",
    "computer.mac.allow":
      "macOS에서 {app}을(를) 허용해야 합니다. ‘시스템 설정’ > ‘개인정보 보호 및 보안’에 스위치가 두 개 있습니다.",
    "computer.mac.accessibility": "손쉬운 사용",
    "computer.mac.accessibility.for": "클릭, 키, 메뉴에 필요",
    "computer.mac.screen": "화면 및 시스템 오디오 녹음",
    "computer.mac.screen.for": "창의 화면에 필요",
    "computer.mac.on": "허용됨",
    "computer.mac.off": "아직 허용 안 됨",
    "computer.mac.open": "시스템 설정 열기",
    "computer.mac.again":
      "스위치가 켜져 있는데도 ‘아직 허용 안 됨’으로 나오나요? 그 목록에서 −로 {app}을(를) 빼고 버튼을 다시 누르세요. 서명이 없는 앱을 업데이트하면 macOS가 허용을 잊습니다.",
    "computer.experimental": "실험 기능",
    "computer.background.fact.programs":
      "크리처가 연 VS Code, Obsidian 같은 프로그램은 모두 조작할 수 있습니다. 다른 프로그램은 대부분 클릭과 입력이 되고, Chrome과 Edge에서는 클릭만 됩니다.",
    "computer.background.fact.yours":
      "내 창은 부탁할 때 사용하고, 내가 그 창에서 작업하는 동안에는 기다립니다.",
    "computer.background.fact.sound":
      "크리처는 자기 프로그램이 내는 소리를 듣습니다. Microsoft Store 앱도 마찬가지입니다. 사용자도 쓰는 프로그램의 소리는 듣지 못합니다.",
    "computer.background.fact.unsaved":
      "세션이 멈춰도 저장하지 않은 내용이 있는 프로그램은 열려 있습니다.",
    "computer.seat.facts": "알아 둘 점",
    "computer.seat.fact.account":
      "나와 분리되어 있지 않습니다. 내 Windows 계정으로 실행되므로 크리처가 내 파일, 프로그램, 로그인한 웹사이트에 접근할 수 있습니다. 분리된 곳이 필요하면 Linux 데스크톱을 쓰세요.",
    "computer.seat.fact.administrator":
      "Windows가 관리자 승인을 한 번 요청합니다. Windows Home에는 이 기능이 없습니다.",
    "computer.seat.fact.password":
      "다시 시작할 때마다, 그리고 절전 후에도 Windows가 PIN이 아닌 암호를 물을 수 있습니다. KohakuTerrarium은 암호를 볼 수 없습니다.",
    "computer.seat.fact.one":
      "자리는 컴퓨터마다 하나입니다. 열려 있는 동안에는 컴퓨터를 다시 시작하거나 끌 수 없으니 먼저 자리를 로그아웃하세요.",
    "computer.seat.fact.startup":
      "Windows와 함께 시작하는 프로그램이 그 안에서도 한 번 더 켜져 메모리를 씁니다.",
    "computer.seat.open": "자리 열기",
    "computer.seat.off": "기능 끄기",
    "computer.seat.off.confirm":
      "자리를 로그아웃하고 기능을 끌까요? 저장하지 않은 것은 사라집니다. Windows가 관리자 승인을 요청합니다.",
    "computer.seat.signOut": "자리 로그아웃",
    "computer.seat.signOut.confirm":
      "자리와 그 안의 모든 프로그램을 끝낼까요? 저장하지 않은 것은 사라집니다.",
    "computer.seat.sound": "자리 소리 듣기",
    "computer.seat.card":
      "{program}이(가) {card}에서 실행되고 있습니다. 더 강한 그래픽 카드는 {better}입니다. 크리처에게 그쪽에서 실행하는 방법을 알려 주었습니다.",
    "computer.reason.seat_off":
      "꺼져 있습니다. 열면 관리자 승인을 요청하고, 이어서 암호를 물을 수 있습니다.",
    "computer.reason.seat_closed": "열려 있지 않습니다. 열면 Windows 암호를 물을 수 있습니다.",
    "computer.reason.windows_home": "Windows Home에는 두 번째 자리가 없습니다.",
    "computer.stage.administrator": "Windows가 관리자 승인을 요청하고 있습니다.",
    "computer.stage.password":
      "자리를 여는 중입니다. 이 컴퓨터에서 Windows가 암호를 물으면 PIN이 아니라 암호를 입력하세요.",
    "computer.stage.clickFirst":
      "먼저 Windows의 암호 입력란을 클릭한 다음, PIN이 아니라 암호를 입력하세요.",
    "computer.stage.refused": "관리자가 승인하지 않았습니다",
    "computer.stage.notOpened": "암호 창이 닫혔거나 암호가 틀렸습니다",
    "computer.stage.noAnswer": "아무도 암호를 입력하지 않았습니다",
    "computer.stage.heldElsewhere":
      "다른 프로그램이 이 자리를 보여 주고 있습니다. 먼저 그쪽을 닫으세요",
    "computer.stage.locked":
      "Windows가 이 계정을 자리로 다시 들여보내지 않습니다. 자리를 로그아웃한 뒤 다시 열거나, 관리자에게 계정을 Remote Desktop Users 그룹에 추가해 달라고 하세요.",
    "computer.deaf.sound_server_missing":
      "여기서는 소리를 들을 수 없습니다. 이 Linux에 사운드 서버가 없습니다. 소리를 들으려면 설치한 뒤 데스크톱을 다시 시작하세요: sudo apt-get install -y pulseaudio pulseaudio-utils",
    "computer.deaf.sound_recorder_missing":
      "여기서는 소리를 들을 수 없습니다. 녹음하는 프로그램이 없습니다. 설치한 뒤 데스크톱을 다시 시작하세요: sudo apt-get install -y pulseaudio-utils",
    "computer.unwalled": "그곳의 프로그램은 터미널처럼 내 파일에 접근할 수 있습니다.",
    "computer.shared":
      "한 번에 한 크리처만 쓸 수 있습니다. 다른 크리처는 누가 쓰고 있는지 알게 됩니다.",
    "computer.setUp": "설치",
    "computer.setUpAgain": "다시 설치",
    "computer.settingUp": "설치하는 중입니다. 몇 분 걸립니다.",
    "computer.stage.step": "{of}단계 중 {now}단계입니다.",
    "computer.stage.download": "{name} 내려받는 중: {now} / {of} MB.",
    "computer.stage.words": "글자를 읽는 구성 요소 내려받는 중: {now} / {of} MB.",
    "computer.stage.unpack": "{name} 압축을 푸는 중입니다.",
    "computer.stage.android": "Android를 처음 시작하는 중입니다.",
    "computer.stage.debian": "Debian을 가져오는 중입니다.",
    "computer.stage.wsl": "WSL을 설치하는 중입니다.",
    "computer.stage.wslMissing":
      "WSL이 아직 설치되지 않았습니다. 터미널을 관리자 권한으로 열어 wsl --install을 실행하고 Windows를 다시 시작한 뒤, 여기에서 다시 설치하세요.{why}",
    "computer.stage.wslRestart":
      "WSL은 설치되었지만 아직 실행되지 않습니다. Windows를 다시 시작한 뒤, 여기에서 다시 설치하세요.",
    "computer.stage.programs": "프로그램을 설치하는 중입니다.",
    "computer.failed": "설치하지 못했습니다: {detail}",
    "computer.clear": "모두 삭제",
    "computer.clear.confirm": "이곳의 모든 데스크톱과 그 안의 파일, 설치한 것을 삭제할까요?",
    "computer.clear.confirm.open":
      "크리처가 여기서 연 프로그램을 닫고 설치한 것을 삭제할까요? 내 파일은 그대로 남습니다.",
    "computer.reason.image_missing": "아직 설치되지 않았습니다. 약 {size} GB가 필요합니다.",
    "computer.reason.driver_missing": "아직 설치되지 않았습니다. 약 {size} GB가 필요합니다.",
    "computer.reason.image_older":
      "사용할 수 있지만 글자를 더 정확히 읽는 기능 같은 새 부분이 아직 없습니다. 다시 설치하면 약 {size} GB가 필요하며, 새 데스크톱부터 적용됩니다.",
    "computer.reason.system_older":
      "사용할 수 있지만 글자를 더 정확히 읽는 기능 같은 새 부분이 아직 없습니다. 다시 설치하면 추가됩니다. WSL에서 실행 중인 데스크톱은 먼저 종료되고 파일은 남습니다.",
    "computer.reason.runtime_missing":
      "사용할 수 있지만 크리처가 그곳의 글자를 읽지 못합니다. Microsoft Visual C++ 런타임이 없기 때문입니다. Microsoft에서 받아 설치한 다음 세션을 다시 시작하세요.",
    "computer.runtime.get": "Microsoft에서 받기",
    "computer.reason.words_missing":
      "사용할 수 있지만 크리처가 그곳의 글자를 아직 읽지 못합니다. 다시 설치하면 읽을 수 있으며 약 {size} GB가 필요합니다.",
    "computer.reason.reader_missing":
      "사용할 수 있지만 크리처가 그곳의 글자를 잘못 읽거나 아예 읽지 못합니다. 설치하면 글자를 잘 읽는 구성 요소를 받으며 약 {size} GB가 필요합니다.",
    "computer.reason.no_driver": "이 종류의 프로세서에 맞는 드라이버가 없습니다.",
    "computer.reason.system_missing": "아직 설치되지 않았습니다. 약 {size} GB가 필요합니다.",
    "computer.reason.wsl_not_installed":
      "아직 설치되지 않았습니다. 약 {size} GB가 필요합니다. 먼저 WSL을 설치합니다. Windows가 관리자 승인을 요청하며, 다시 시작해야 할 수 있습니다.",
    "computer.reason.docker_missing": "Docker가 설치되어 있지 않습니다.",
    "computer.reason.docker_not_running":
      "Docker가 실행되고 있지 않습니다. 시작한 뒤 새로 고치세요.",
    "computer.reason.docker_windows_containers":
      "Docker가 Windows 컨테이너로 설정되어 있습니다. Linux 컨테이너가 필요합니다.",
    "computer.reason.wsl_missing": "이 Windows에는 WSL이 없습니다.",
    "computer.reason.not_linux": "Linux에서만 쓸 수 있습니다.",
    "computer.reason.not_windows": "Windows에서만 쓸 수 있습니다.",
    "computer.reason.not_macos": "macOS에서만 됩니다.",
    "computer.reason.macos_older": "macOS 13 이상이 필요합니다.",
    "computer.reason.no_desktop": "이 Mac의 화면에 로그인한 사람이 없습니다.",
    "computer.reason.permissions_missing": "거의 다 됐습니다. macOS의 허용이 필요합니다.",
    "computer.reason.programs_missing": "아직 부족한 것이 있습니다:",
    "computer.reason.hand_missing":
      "설치해야 쓸 수 있습니다. 설치하면 그곳에서 마우스를 움직이고 입력하고 글자를 읽는 구성 요소를 받으며 약 {size} GB가 필요합니다.",
    "computer.reason.sdk_missing":
      "아직 설치되지 않았습니다. 약 {size} GB, 그리고 휴대폰마다 3~4 GB가 더 필요합니다. 이미 있는 Android SDK는 바꾸지 않고 그대로 씁니다.",
    "computer.reason.phone_missing":
      "Google 에뮬레이터는 있습니다. 첫 휴대폰을 준비해야 합니다. 약 {size} GB, 그리고 휴대폰마다 3~4 GB가 더 필요합니다.",
    "computer.reason.no_emulator":
      "Google은 이런 종류의 컴퓨터용 Android 에뮬레이터를 제공하지 않습니다.",
    "computer.licence.title": "Google Android SDK 라이선스",
    "computer.licence.why":
      "에뮬레이터, adb, Android는 이 조건에 따라 Google이 제공합니다. 동의하면 내려받습니다.",
    "computer.licence.accept": "동의하고 설치",
    "computer.new.title": "새 데스크톱",
    "computer.new.hint": "이제부터 만드는 데스크톱에 적용됩니다.",
    "computer.new.network": "인터넷",
    "computer.new.network.hint": "데스크톱의 프로그램이 네트워크에 연결됩니다.",
    "computer.new.project_folder": "프로젝트 폴더",
    "computer.new.project_folder.hint":
      "세션의 작업 폴더를 데스크톱에서도 쓸 수 있으며, 거기서 변경하면 실제 파일이 바뀝니다.",
    "computer.desks.title": "보관 중인 데스크톱",
    "computer.desks.hint": "데스크톱은 삭제할 때까지 프로그램과 파일을 보관합니다.",
    "computer.desks.running": "실행 중",
    "computer.desks.unknown": "세션 {id}",
    "computer.desks.confirm": "이 데스크톱과 그 안의 파일을 삭제할까요?",
  },
  de: {
    "computer.stage.driver": "Was den Browser steuert, wird geladen: {now} von {of} MB.",
    "browser.title": "Browser",
    "browser.hint":
      "Kreaturen öffnen Websites, lesen, klicken und tippen dort. Es ist ein eigener Browser von KohakuTerrarium, nicht der, den du benutzt.",
    "browser.open": "Kreaturen haben einen Browser",
    "browser.open.hint":
      "Gilt für jede Kreatur, auch für laufende. Für eine einzelne lässt es sich in ihrem Plugin „browser“ anders einstellen.",
    "browser.open.missing":
      "Noch nicht bereit, darum können Kreaturen ihn nicht benutzen. Drück unten den Knopf.",
    "browser.program": "Browserprogramm",
    "browser.program.here": "{name} ist da.",
    "browser.program.system":
      "Das Programm {name} dieses Computers wird benutzt, getrennt von deinen eigenen Tabs und Anmeldungen.",
    "browser.program.none": "Hier gibt es noch keinen Browser.",
    "browser.program.driver": "{name} ist da. Was ihn steuert, fehlt noch, {size} MB.",
    "browser.program.notHere": "Für diese Art Computer gibt es keinen Browser.",
    "browser.program.starting": "Es geht los.",
    "browser.program.failed":
      "Es hat nicht geklappt: {detail}. Was angekommen ist, bleibt erhalten.",
    "browser.program.lacks":
      "Chromium fehlen Bibliotheken des Systems. Ein Administrator holt sie mit: {command}",
    "browser.program.oneApp":
      "Solange eine Kreatur ihn benutzt, öffnet sich dein eigener {name} nicht: Ein Klick auf das Symbol bewirkt nichts, und Links können im Browser der Kreatur landen, weil macOS beide für eine App hält. Mit Chromium passiert das nicht.",
    "browser.program.newer": "Es gibt eine neuere Version.",
    "browser.program.update": "Aktualisieren",
    "browser.program.goOn": "Weitermachen",
    "browser.program.setUp": "Installieren ({size} MB)",
    "browser.program.download": "Chromium herunterladen ({size} MB)",
    "browser.program.remove": "Chromium löschen",
    "browser.logins": "Anmeldungen bei Websites",
    "browser.logins.hint":
      "Für Websites, die ein Konto verlangen. Melde dich hier einmal an, dann sind alle Kreaturen mit dem Browser angemeldet; die Anmeldung bleibt auf diesem Computer, getrennt von deinem eigenen Browser. Das Fenster öffnet sich auf dem Computer, auf dem KohakuTerrarium läuft. Wähle „Angemeldet bleiben“, wo eine Website es anbietet.",
    "browser.logins.signIn": "In einem Fenster anmelden",
    "browser.logins.here": "Hier anmelden",
    "browser.logins.hereDone": "Fertig",
    "browser.logins.open":
      "Das Fenster ist offen. Bis es zu ist, warten Kreaturen mit dem Browser.",
    "browser.logins.done": "Fertig, Fenster schließen",
    "browser.logins.signedIn": "Angemeldet bei {sites}.",
    "browser.logins.elsewhere":
      "Anmeldungen aus {others} gelten in {name} nicht: Melde dich neu an. Die alten bleiben, bis du sie leerst.",
    "browser.program.otherPython":
      "KohakuTerrarium läuft seit dem Update mit einem anderen Python. Was {name} steuert, muss neu geladen werden, {size} MB.",
    "browser.program.use": "Verwendeter Browser",
    "browser.logins.noScreen": "Dieser Computer hat keinen Bildschirm für ein Fenster.",
    "browser.logins.empty": "Leeren",
    "browser.logins.empty.confirm":
      "Alle Anmeldungen und alles, was Websites hier gespeichert haben, vergessen?",
    "computer.places.title": "Wo Kreaturen arbeiten",
    "computer.places.hint":
      "Ein Bildschirm, auf dem Kreaturen Programme mit Maus und Tastatur benutzen. Jede Kreatur darf die eingeschalteten Orte benutzen. Sind es mehrere, wird normalerweise der zuerst eingeschaltete benutzt.",
    "computer.place.linux.docker.hint":
      "Jede Kreatur bekommt einen Desktop in einem Container, getrennt von deinen Dateien. Braucht Docker.",
    "computer.place.linux.wsl.hint":
      "Dasselbe ohne Docker, in einem eigenen kleinen Linux-System. Deine WSL-Systeme bleiben unberührt.",
    "computer.place.linux.direct.hint":
      "Ein unsichtbarer Bildschirm neben deinem, mit den Programmen dieses Computers.",
    "computer.place.android.hint":
      "Jede Kreatur bekommt ein eigenes Telefon in Googles Emulator, ohne Fenster, getrennt von deinem Telefon und deinen Dateien. Der Projektordner ist nicht darauf.",
    "computer.place.windows.background.hint":
      "Unter Windows empfohlen. Kreaturen öffnen Programme in Fenstern hinter deinen. Deine Maus, deine Tastatur und dein aktives Fenster bleiben unberührt.",
    "computer.place.windows.seat.hint":
      "Ein zweiter Desktop dieses Windows mit eigener Maus, eigener Tastatur und eigenem vorderen Fenster, für 3D, Zeichnen und Spiele. Auf deinen Monitoren siehst du ihn nicht; schau ihm neben dem Gespräch zu.",
    "computer.place.macos.background.hint":
      "Auf einem Mac empfohlen. Kreaturen öffnen Programme in Fenstern hinter deinen. Maus, Tastatur und das Fenster, in dem du bist, bleiben deine.",
    "computer.mac.fact.tried":
      "Neu: von einem Skript auf Macs mit macOS 15 und 26 ausprobiert, noch von keinem Menschen. Sag uns, was nicht geht.",
    "computer.mac.fact.programs":
      "Klicks, Tippen, Kurzbefehle und Menüs gehen in den meisten Programmen. Programme, die ihr ganzes Fenster selbst zeichnen, etwa Spiele, bekommen manches vielleicht nicht mit, und solche mit Tk nehmen keine Klicks an.",
    "computer.mac.fact.yours":
      "Ein Fenster von dir benutzt eine Kreatur, wenn du darum bittest, und sie wartet, solange du darin arbeitest. Ein Programm mit Fenstern von dir beendet sie nie.",
    "computer.mac.fact.sound":
      "Ab macOS 14.2 hört die Kreatur, was die von ihr geöffneten Programme abspielen. Ein Programm, das du auch benutzt, hört sie nicht. Beim ersten Mal fragt macOS dich vielleicht.",
    "computer.mac.fact.unsaved":
      "Ein Fenster mit nicht gesicherter Arbeit bleibt offen, wenn die Sitzung endet, und fragt dich.",
    "computer.mac.allow":
      "macOS muss das für {app} erlauben: zwei Schalter in Systemeinstellungen > Datenschutz & Sicherheit.",
    "computer.mac.accessibility": "Bedienungshilfen",
    "computer.mac.accessibility.for": "für Klicks, Tasten und Menüs",
    "computer.mac.screen": "Bildschirm- & Systemaudioaufnahme",
    "computer.mac.screen.for": "für Bilder der Fenster",
    "computer.mac.on": "Erlaubt",
    "computer.mac.off": "Noch nicht erlaubt",
    "computer.mac.open": "Systemeinstellungen öffnen",
    "computer.mac.again":
      "Der Schalter ist an, und hier steht trotzdem „Noch nicht erlaubt“? Nimm {app} mit − aus der Liste und drücke den Knopf noch einmal. macOS vergisst die Erlaubnis, wenn eine App ohne Signatur aktualisiert wurde.",
    "computer.experimental": "Experimentell",
    "computer.background.fact.programs":
      "VS Code, Obsidian und ähnliche Programme lassen sich ganz bedienen, wenn eine Kreatur sie startet. In den meisten anderen gehen Klicken und Tippen, in Chrome und Edge nur Klicken.",
    "computer.background.fact.yours":
      "Ein Fenster von dir benutzt eine Kreatur, wenn du sie darum bittest, und sie wartet, solange du darin arbeitest.",
    "computer.background.fact.sound":
      "Die Kreatur hört, was ihre eigenen Programme abspielen, auch Apps aus dem Microsoft Store. Ein Programm, das du auch benutzt, hört sie nicht.",
    "computer.background.fact.unsaved":
      "Ein Programm mit ungespeicherter Arbeit bleibt offen, wenn die Sitzung endet.",
    "computer.seat.facts": "Gut zu wissen",
    "computer.seat.fact.account":
      "Er ist nicht von dir getrennt: Er läuft unter deinem Windows-Konto, Kreaturen erreichen also deine Dateien, deine Programme und Websites, bei denen du angemeldet bist. Für einen getrennten Ort nimm einen Linux-Desktop.",
    "computer.seat.fact.administrator":
      "Windows fragt einmal nach einem Administrator. Unter Windows Home gibt es das nicht.",
    "computer.seat.fact.password":
      "Nach einem Neustart und nach dem Energiesparen fragt Windows vielleicht nach deinem Passwort, nicht nach der PIN. KohakuTerrarium sieht es nie.",
    "computer.seat.fact.one":
      "Es gibt einen Platz pro Computer. Solange er offen ist, lässt sich der Computer nicht neu starten oder herunterfahren; melde den Platz vorher ab.",
    "computer.seat.fact.startup":
      "Programme, die mit Windows starten, starten dort noch einmal und brauchen Speicher.",
    "computer.seat.open": "Platz öffnen",
    "computer.seat.off": "Ausschalten",
    "computer.seat.off.confirm":
      "Den Platz abmelden und die Funktion ausschalten? Was dort nicht gespeichert ist, geht verloren. Windows fragt nach einem Administrator.",
    "computer.seat.signOut": "Platz abmelden",
    "computer.seat.signOut.confirm":
      "Den Platz mit allen Programmen darin beenden? Was dort nicht gespeichert ist, geht verloren.",
    "computer.seat.sound": "Ton des Platzes hören",
    "computer.seat.card":
      "{program} läuft auf {card}; stärker ist {better}. Kreaturen wissen, wie sie es dort starten.",
    "computer.reason.seat_off":
      "Aus. Beim Öffnen fragt Windows nach einem Administrator, dann vielleicht nach deinem Passwort.",
    "computer.reason.seat_closed":
      "Nicht offen. Beim Öffnen fragt Windows vielleicht nach deinem Passwort.",
    "computer.reason.windows_home": "Windows Home hat keinen zweiten Platz.",
    "computer.stage.administrator": "Windows fragt jetzt nach einem Administrator.",
    "computer.stage.password":
      "Der Platz wird geöffnet. Wenn Windows an diesem Computer nach deinem Passwort fragt, gib das Passwort ein, nicht die PIN.",
    "computer.stage.clickFirst":
      "Klicke zuerst in das Passwortfeld von Windows und gib dann das Passwort ein, nicht die PIN.",
    "computer.stage.refused": "der Administrator hat nicht zugestimmt",
    "computer.stage.notOpened": "die Passwortfrage wurde geschlossen, oder das Passwort war falsch",
    "computer.stage.noAnswer": "niemand hat das Passwort eingegeben",
    "computer.stage.heldElsewhere":
      "ein anderes Programm zeigt den Platz; schließe ihn zuerst dort",
    "computer.stage.locked":
      "Windows lässt dein Konto nicht zurück auf den Platz. Melde den Platz ab und öffne ihn neu, oder lass einen Administrator dein Konto in die Gruppe Remote Desktop Users aufnehmen.",
    "computer.deaf.sound_server_missing":
      "Hier ist nichts zu hören: Dieses Linux hat keinen Soundserver. Installiere einen und starte den Desktop neu: sudo apt-get install -y pulseaudio pulseaudio-utils",
    "computer.deaf.sound_recorder_missing":
      "Hier ist nichts zu hören: Das Programm, das Ton aufnimmt, fehlt. Installiere es und starte den Desktop neu: sudo apt-get install -y pulseaudio-utils",
    "computer.unwalled": "Programme dort erreichen deine Dateien, wie in einem Terminal.",
    "computer.shared":
      "Nur eine Kreatur auf einmal kann ihn benutzen; die anderen erfahren, wer ihn hat.",
    "computer.setUp": "Einrichten",
    "computer.setUpAgain": "Erneut einrichten",
    "computer.settingUp": "Wird eingerichtet; das dauert einige Minuten.",
    "computer.stage.step": "Schritt {now} von {of}.",
    "computer.stage.download": "{name} wird heruntergeladen: {now} von {of} MB.",
    "computer.stage.words": "Texterkennung wird heruntergeladen: {now} von {of} MB.",
    "computer.stage.unpack": "{name} wird entpackt.",
    "computer.stage.android": "Android startet zum ersten Mal.",
    "computer.stage.debian": "Debian wird geholt.",
    "computer.stage.wsl": "WSL wird installiert.",
    "computer.stage.wslMissing":
      "WSL ist noch nicht installiert. Öffne ein Terminal als Administrator, führe wsl --install aus, starte Windows neu und richte es dann hier erneut ein.{why}",
    "computer.stage.wslRestart":
      "WSL ist installiert, läuft aber noch nicht. Starte Windows neu und richte es dann hier erneut ein.",
    "computer.stage.programs": "Programme werden installiert.",
    "computer.failed": "Das Einrichten hat nicht geklappt: {detail}",
    "computer.clear": "Alles löschen",
    "computer.clear.confirm":
      "Alle Desktops dieses Orts samt ihren Dateien und allem, was dafür eingerichtet wurde, löschen?",
    "computer.clear.confirm.open":
      "Die Programme schließen, die Kreaturen hier geöffnet haben, und löschen, was eingerichtet wurde? Deine Dateien bleiben.",
    "computer.reason.image_missing": "Noch nicht eingerichtet; braucht etwa {size} GB.",
    "computer.reason.driver_missing": "Noch nicht eingerichtet; braucht etwa {size} GB.",
    "computer.reason.image_older":
      "Funktioniert, aber neuere Teile fehlen, etwa eine bessere Texterkennung. Erneutes Einrichten braucht etwa {size} GB; neue Desktops haben sie dann.",
    "computer.reason.system_older":
      "Funktioniert, aber neuere Teile fehlen, etwa eine bessere Texterkennung. Erneutes Einrichten holt sie; laufende Desktops in WSL enden vorher, ihre Dateien bleiben.",
    "computer.reason.runtime_missing":
      "Funktioniert, aber Kreaturen können dort keinen Text lesen: Es fehlt die Visual-C++-Laufzeit von Microsoft. Installiere sie von Microsoft und starte die Sitzung danach neu.",
    "computer.runtime.get": "Bei Microsoft holen",
    "computer.reason.words_missing":
      "Funktioniert, aber Kreaturen können dort noch keinen Text lesen. Erneutes Einrichten holt die Texterkennung, etwa {size} GB.",
    "computer.reason.reader_missing":
      "Funktioniert, aber Kreaturen lesen Text dort schlecht oder gar nicht. Einrichten holt eine gute Texterkennung, etwa {size} GB.",
    "computer.reason.no_driver": "Für den Prozessor dieses Computers gibt es keinen Treiber.",
    "computer.reason.system_missing": "Noch nicht eingerichtet; braucht etwa {size} GB.",
    "computer.reason.wsl_not_installed":
      "Noch nicht eingerichtet; braucht etwa {size} GB. Zuerst wird WSL installiert: Windows fragt nach einem Administrator und muss eventuell neu starten.",
    "computer.reason.docker_missing": "Docker ist nicht installiert.",
    "computer.reason.docker_not_running": "Docker läuft nicht. Starte es und lade dann neu.",
    "computer.reason.docker_windows_containers":
      "Docker ist auf Windows-Container eingestellt; hier braucht es Linux-Container.",
    "computer.reason.wsl_missing": "Dieses Windows hat kein WSL.",
    "computer.reason.not_linux": "Nur unter Linux.",
    "computer.reason.not_windows": "Nur unter Windows.",
    "computer.reason.not_macos": "Nur auf macOS.",
    "computer.reason.macos_older": "Braucht macOS 13 oder neuer.",
    "computer.reason.no_desktop": "Am Bildschirm dieses Mac ist niemand angemeldet.",
    "computer.reason.permissions_missing": "Fast fertig: macOS muss es noch erlauben.",
    "computer.reason.programs_missing": "Es fehlt noch etwas:",
    "computer.reason.hand_missing":
      "Funktioniert erst nach dem Einrichten. Dabei wird geladen, was dort die Maus bewegt, tippt und Text liest, etwa {size} GB.",
    "computer.reason.sdk_missing":
      "Noch nicht eingerichtet; braucht etwa {size} GB und je Telefon 3 bis 4 GB mehr. Ein vorhandenes Android-SDK wird benutzt und bleibt, wie es ist.",
    "computer.reason.phone_missing":
      "Googles Emulator ist da. Das erste Telefon muss noch vorbereitet werden; braucht etwa {size} GB und je Telefon 3 bis 4 GB mehr.",
    "computer.reason.no_emulator":
      "Für diese Art Computer gibt es von Google keinen Android-Emulator.",
    "computer.licence.title": "Googles Lizenz für das Android-SDK",
    "computer.licence.why":
      "Der Emulator, adb und Android selbst kommen von Google unter diesen Bedingungen. Heruntergeladen wird erst, wenn du zustimmst.",
    "computer.licence.accept": "Zustimmen und einrichten",
    "computer.new.title": "Neue Desktops",
    "computer.new.hint": "Für Desktops, die ab jetzt entstehen.",
    "computer.new.network": "Internet",
    "computer.new.network.hint": "Programme auf dem Desktop erreichen das Netz.",
    "computer.new.project_folder": "Projektordner",
    "computer.new.project_folder.hint":
      "Der Arbeitsordner der Sitzung liegt auf dem Desktop, und Änderungen daran sind echt.",
    "computer.desks.title": "Aufbewahrte Desktops",
    "computer.desks.hint": "Ein Desktop behält Programme und Dateien, bis er gelöscht wird.",
    "computer.desks.running": "läuft",
    "computer.desks.unknown": "Sitzung {id}",
    "computer.desks.confirm": "Diesen Desktop samt seinen Dateien löschen?",
  },
}
