"""What is said when this computer refuses a file or a folder."""

WORDS: dict[str, tuple[str, ...]] = {
    "The disk is full, so {path} could not be written. Free some space.": (
        "磁碟滿了，所以沒辦法寫入 {path}。請清出一些空間。",
        "磁盘满了，所以没办法写入 {path}。请清出一些空间。",
        "ディスクがいっぱいのため、{path} に書き込めませんでした。空きを作ってください。",
        "디스크가 가득 차서 {path}에 쓰지 못했습니다. 공간을 비워 주세요.",
        "Der Datenträger ist voll, darum konnte {path} nicht geschrieben werden. Bitte Platz schaffen.",
    ),
    "This computer does not let KT use {path}. It may be read-only, belong to another account, or be held by another program such as an antivirus or OneDrive.": (
        "這台電腦不讓 KT 使用 {path}。它可能是唯讀、屬於另一個帳號，或正被別的程式佔用，例如防毒軟體或 OneDrive。",
        "这台电脑不让 KT 使用 {path}。它可能是只读、属于另一个账号，或正被别的程序占用，例如杀毒软件或 OneDrive。",
        "このコンピューターでは KT が {path} を使えません。読み取り専用か、別のアカウントのものか、ウイルス対策ソフトや OneDrive などのプログラムが使用中かもしれません。",
        "이 컴퓨터에서 KT가 {path}을(를) 쓸 수 없습니다. 읽기 전용이거나, 다른 계정의 것이거나, 백신이나 OneDrive 같은 다른 프로그램이 사용 중일 수 있습니다.",
        "Dieser Computer lässt KT {path} nicht benutzen. Vielleicht ist es schreibgeschützt, gehört einem anderen Konto oder wird von einem anderen Programm gehalten, etwa einem Virenscanner oder OneDrive.",
    ),
    "Another program is using {path}, such as an antivirus or OneDrive. It can be used once that program lets go of it.": (
        "別的程式正在使用 {path}，例如防毒軟體或 OneDrive。等它放開後就能使用。",
        "别的程序正在使用 {path}，例如杀毒软件或 OneDrive。等它放开后就能使用。",
        "ほかのプログラム（ウイルス対策ソフトや OneDrive など）が {path} を使っています。そのプログラムが手放せば使えます。",
        "백신이나 OneDrive 같은 다른 프로그램이 {path}을(를) 사용 중입니다. 그 프로그램이 놓아주면 쓸 수 있습니다.",
        "Ein anderes Programm benutzt {path}, etwa ein Virenscanner oder OneDrive. Sobald es die Datei loslässt, geht es wieder.",
    ),
    "{path} is on a disk that can only be read.": (
        "{path} 所在的磁碟只能讀取。",
        "{path} 所在的磁盘只能读取。",
        "{path} のあるディスクは読み取り専用です。",
        "{path}이(가) 있는 디스크는 읽기만 할 수 있습니다.",
        "{path} liegt auf einem Datenträger, der nur gelesen werden kann.",
    ),
    "{path} cannot be reached, because {drive} is not there.": (
        "找不到 {drive}，所以沒辦法使用 {path}。",
        "找不到 {drive}，所以没办法使用 {path}。",
        "{drive} が見つからないため、{path} を使えません。",
        "{drive}이(가) 없어서 {path}을(를) 쓸 수 없습니다.",
        "{path} ist nicht erreichbar, weil {drive} nicht da ist.",
    ),
    "{drive} is not there. Connect that drive, or choose another folder.": (
        "找不到 {drive}。請接上那個磁碟，或改選別的資料夾。",
        "找不到 {drive}。请接上那个磁盘，或改选别的文件夹。",
        "{drive} が見つかりません。そのドライブをつなぐか、別のフォルダーを選んでください。",
        "{drive}이(가) 없습니다. 그 드라이브를 연결하거나 다른 폴더를 고르세요.",
        "{drive} ist nicht da. Das Laufwerk anschließen oder einen anderen Ordner wählen.",
    ),
    "The disk of {path} gave an error. Look whether it is still in order.": (
        "{path} 所在的磁碟發生錯誤。請檢查磁碟是否正常。",
        "{path} 所在的磁盘发生错误。请检查磁盘是否正常。",
        "{path} のあるディスクでエラーが起きました。ディスクに問題がないか確かめてください。",
        "{path}이(가) 있는 디스크에서 오류가 났습니다. 디스크가 정상인지 확인하세요.",
        "Der Datenträger von {path} meldete einen Fehler. Prüfen, ob er noch in Ordnung ist.",
    ),
    "Cannot read {path}. Check the YAML and file permissions.": (
        "讀不了 {path}。請檢查它的 YAML 和檔案權限。",
        "读不了 {path}。请检查它的 YAML 和文件权限。",
        "{path} を読めません。YAML とファイルの権限を確かめてください。",
        "{path}을(를) 읽을 수 없습니다. YAML과 파일 권한을 확인하세요.",
        "{path} ist nicht lesbar. YAML und Dateirechte prüfen.",
    ),
    "Working directory does not exist: {path}": (
        "工作資料夾不存在：{path}",
        "工作文件夹不存在：{path}",
        "作業フォルダーがありません: {path}",
        "작업 폴더가 없습니다: {path}",
        "Der Arbeitsordner ist nicht da: {path}",
    ),
    "Working directory is not a directory: {path}": (
        "工作資料夾不是資料夾：{path}",
        "工作文件夹不是文件夹：{path}",
        "作業フォルダーがフォルダーではありません: {path}",
        "작업 폴더가 폴더가 아닙니다: {path}",
        "Der Arbeitsordner ist kein Ordner: {path}",
    ),
}
