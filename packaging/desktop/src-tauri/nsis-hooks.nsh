!include "FileFunc.nsh"
!include "TextFunc.nsh"
!define KT_HOOKS "${__FILEDIR__}"
; A variable the bundler's template does not have would be taken as text.
!pragma warning error 6000

; There while this setup.exe puts itself in the place of an installed KT: the uninstaller of that one,
; also that of an .msi (leave_app.py), then keeps what the new one goes on with. Windows ends it with the process.
!define KT_REPLACING "Global\KohakuTerrarium-replacing"
; 1 in an uninstaller that another installer of KT runs.
Var KtReplaced
; What the uninstaller found as the start of the app at login.
Var KtAppStart
; Names the KT that is open while files are copied.
Var KtOpen
; What the last window of setup says.
Var KtFinish
!define MUI_FINISHPAGE_TEXT "$KtFinish"
; What stands above the full bar at the end.
Var KtDone
CompletedText "$KtDone"
; KT_UNPACKED_KB, what the first start unpacks into the folder of the settings; stage_runtime.py writes it.
!include "${KT_HOOKS}\..\stage\unpacked-size.nsh"
; The words, $(kt...), are in setup/words, one file for each language, the pictures in setup/pictures.
!define MUI_HEADERIMAGE_RIGHT

; Draws the picture FILE anew with a width of $R1 and a height of $R2 pixels, smoothly; Windows would only leave out lines of it.
!macro KT_FIT FILE
  System::Call '*(i 1, p 0, i 0, i 0) p .R3'
  System::Call 'gdiplus::GdiplusStartup(*p .R4, p R3, p 0)'
  System::Free $R3
  System::Call 'gdiplus::GdipCreateBitmapFromFile(w "${FILE}", *p .R5)'
  System::Call 'gdiplus::GdipCreateBitmapFromScan0(i R1, i R2, i 0, i 0x21808, p 0, *p .R6)' ; 24 bits a pixel
  System::Call 'gdiplus::GdipGetImageGraphicsContext(p R6, *p .R7)'
  System::Call 'gdiplus::GdipSetInterpolationMode(p R7, i 7)' ; bicubic, of high quality
  IntOp $R1 $R1 + 2 ; its soft edge lies outside
  IntOp $R2 $R2 + 2
  System::Call 'gdiplus::GdipDrawImageRectI(p R7, p R5, i -1, i -1, i R1, i R2)'
  System::Call 'gdiplus::GdipDeleteGraphics(p R7)'
  System::Call 'gdiplus::GdipDisposeImage(p R5)' ; lets go of the file
  System::Call 'gdiplus::GdipSaveImageToFile(p R6, w "${FILE}", g "{557CF400-1A04-11D3-9A73-0000F81EF32E}", p 0)'
  System::Call 'gdiplus::GdipDisposeImage(p R6)'
  System::Call 'gdiplus::GdiplusShutdown(p R4)'
!macroend

; The picture in the head of a page, in the size it has on this screen.
!macro KT_FIT_HEAD
  GetDlgItem $R0 $HWNDPARENT 1046
  System::Call '*(i 0, i 0, i 0, i 0) p .R3'
  System::Call 'user32::GetClientRect(p R0, p R3)'
  System::Call '*$R3(i, i, i .R1, i .R2)'
  System::Free $R3
  !insertmacro KT_FIT "$PLUGINSDIR\modern-header.bmp"
  SetBrandingImage /IMGID=1046 /RESIZETOFIT "$PLUGINSDIR\modern-header.bmp"
!macroend

; The bar of the installation moves on while one large file is unpacked: STATE is 1 for a bar without an end, 0 for the one of NSIS.
!macro KT_BAR STATE
  FindWindow $R7 "#32770" "" $HWNDPARENT
  GetDlgItem $R7 $R7 1004
  System::Call 'user32::GetWindowLongW(p R7, i -16) i .R8'
  !if ${STATE} = 1
    IntOp $R8 $R8 | 8 ; PBS_MARQUEE
  !else
    IntOp $R8 $R8 & 0xFFFFFFF7
  !endif
  System::Call 'user32::SetWindowLongW(p R7, i -16, i R8)'
  SendMessage $R7 0x40A ${STATE} 30 ; PBM_SETMARQUEE
!macroend

; The uninstaller also gets the file for what it ends that has to start again.
!macro KT_REPLACE
  InitPluginsDir
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_WORKERS_FILE", t "$PLUGINSDIR\kt-workers.txt")'
  System::Call 'kernel32::CreateMutexW(p 0, i 0, w "${KT_REPLACING}") p .R8'
!macroend

; Runs installer.ps1 with ACTION, as text so that no policy on script files stops it.
!macro KT_RUN ACTION
  InitPluginsDir
  File "/oname=$PLUGINSDIR\kt-installer.ps1" "${KT_HOOKS}\installer.ps1"
  File "/oname=$PLUGINSDIR\kt-removal.ps1" "${KT_HOOKS}\..\..\..\src\kohakuterrarium\launcher\removal.ps1"
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_REMOVAL", t "$PLUGINSDIR\kt-removal.ps1")'
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_NOTE_FILE", t "$PLUGINSDIR\kt-note.txt")'
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_INSTALLER", t "$PLUGINSDIR\kt-installer.ps1")'
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_APP_PYTHON", t "$INSTDIR\python\")'
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_SERVERS_FILE", t "$PLUGINSDIR\kt-servers.txt")'
  ReadEnvStr $R8 KT_WORKERS_FILE
  ${If} $R8 == ""
    System::Call 'kernel32::SetEnvironmentVariable(t "KT_WORKERS_FILE", t "$PLUGINSDIR\kt-workers.txt")'
  ${EndIf}
  nsExec::Exec `"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "& ([scriptblock]::Create([IO.File]::ReadAllText($$env:KT_INSTALLER))) ${ACTION}"`
  Pop $R8
!macroend

; Runs ACTION and puts what it noted into $R7.
!macro KT_ASK ACTION
  !insertmacro KT_RUN "${ACTION}"
  StrCpy $R7 ""
  ClearErrors
  FileOpen $R8 "$PLUGINSDIR\kt-note.txt" r
  ${IfNot} ${Errors}
    FileReadWord $R8 $R7 ; the byte order mark
    StrCpy $R7 ""
    ${Do}
      ClearErrors
      FileReadUTF16LE $R8 $R6
      ${If} ${Errors}
        ${ExitDo}
      ${EndIf}
      StrCpy $R7 "$R7$R6"
    ${Loop}
    FileClose $R8
  ${EndIf}
!macroend

; The bundler's code that comes after it has Windows close the app, which saves its sessions first.
!macro KT_SAY_WAIT
  DetailPrint "$(ktSaves)"
!macroend

; Without a last window, what was noted goes where Windows keeps it.
!macro KT_LOG
  ${If} $R7 != ""
    ${If} ${Silent}
    ${OrIf} $PassiveMode = 1
      !insertmacro KT_RUN "log"
    ${EndIf}
  ${EndIf}
!macroend

; Installs into a folder of the app's name inside a folder that holds something else,
; as the Browse button does; a path that was typed or given with /D comes without it.
!macro KT_OWN_FOLDER
  ${GetFileName} "$INSTDIR" $R7
  ${DirState} "$INSTDIR" $R8
  ${If} $R8 == 1
  ${AndIf} $R7 != "${PRODUCTNAME}"
  ${AndIfNot} ${FileExists} "$INSTDIR\${MAINBINARYNAME}.exe"
    StrCpy $INSTDIR "$INSTDIR\${PRODUCTNAME}"
    SetOutPath $INSTDIR
  ${EndIf}
!macroend

; KT is installed once: an .msi goes before setup.exe comes. With windows the page of the bundler
; has removed it already; without them nothing did. FindWixInstall is the bundler's and leaves the
; key of the .msi in $R6.
!macro KT_REMOVE_MSI
  Call FindWixInstall
  ${If} $R6 != ""
    !insertmacro KT_RUN "save-servers"
    !insertmacro KT_REPLACE
    ${GetFileName} "$R6" $R7
    StrCpy $R6 "/passive" ; Windows asks for the rights of an administrator
    UserInfo::GetAccountType
    Pop $R8
    ${If} $R8 == "Admin"
      StrCpy $R6 "/qn"
    ${EndIf}
    ExecWait '"$SYSDIR\msiexec.exe" /x $R7 $R6 /norestart' $R8
    SetOutPath $INSTDIR
  ${EndIf}
!macroend

; Starts the workers and the server of a login again that installer.ps1 ended.
!macro KT_START_WORKERS
  ClearErrors
  FileOpen $R8 "$PLUGINSDIR\kt-workers.txt" r
  ${IfNot} ${Errors}
    FileReadWord $R8 $R7 ; the byte order mark
    ${Do}
      ClearErrors
      FileReadUTF16LE $R8 $R7
      ${If} ${Errors}
        ${ExitDo}
      ${EndIf}
      ${TrimNewLines} "$R7" $R7
      ${If} $R7 != ""
        Exec '$R7'
      ${EndIf}
    ${Loop}
    FileClose $R8
  ${EndIf}
!macroend

; What the page about an installed KT does next is known to the uninstaller it runs. On the page for the
; same version of setup.exe only "Uninstall" runs one: that is a farewell. setup/words/English.nsh inserts it:
; the bundler includes that file outside of every section, where VERSION and UNINSTKEY are known.
!define MUI_CUSTOMFUNCTION_GUIINIT KtGuiInit
!define MUI_CUSTOMFUNCTION_UNGUIINIT un.KtGuiInit
!macro KT_GUI_INIT
  Function un.KtGuiInit
    !insertmacro KT_FIT_HEAD
  FunctionEnd

  Function KtGuiInit
    !insertmacro KT_FIT_HEAD
    ; The size that the first and the last page of MUI give their picture.
    System::Call '*(i 0, i 0, i 109, i 193) p .R3'
    System::Call 'user32::MapDialogRect(p $HWNDPARENT, p R3)'
    System::Call '*$R3(i, i, i .R1, i .R2)'
    System::Free $R3
    !insertmacro KT_FIT "$PLUGINSDIR\modern-wizard.bmp"
    Call FindWixInstall
    ReadRegStr $R7 SHCTX "${UNINSTKEY}" "DisplayVersion"
    ${If} $R6 != ""
    ${OrIf} $R7 != "${VERSION}"
      !insertmacro KT_REPLACE
      !insertmacro KT_RUN "save-servers"
    ${EndIf}
  FunctionEnd

  ; An installation that ended before its end leaves nothing stopped, unless the old KT is gone: its uninstaller goes
  ; with it, and that of the new one is written last.
  Function .onInstFailed
    !insertmacro KT_BAR 0
    InitPluginsDir
    ${If} ${FileExists} "$INSTDIR\uninstall.exe"
      !insertmacro KT_START_WORKERS
      ${If} ${FileExists} "$PLUGINSDIR\kt-servers.txt"
        !insertmacro KT_RUN "start-servers"
        !insertmacro KT_RUN "log"
      ${EndIf}
    ${EndIf}
  FunctionEnd
!macroend

; A worker or server that starts at login runs from the app's own Python and holds its files open. Whether an open app
; may be closed is asked first (the bundler's code, which asks again later and then finds none): Cancel changes nothing.
!macro NSIS_HOOK_PREINSTALL
  AddSize ${KT_UNPACKED_KB}
  !insertmacro KT_REMOVE_MSI
  !insertmacro KT_OWN_FOLDER
  !insertmacro KT_SAY_WAIT
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  InitPluginsDir
  File "/oname=$PLUGINSDIR\python-runtime.json" "${KT_HOOKS}\..\python-runtime.json"
  System::Call 'kernel32::SetEnvironmentVariable(t "KT_NEW_PYTHON", t "$PLUGINSDIR\python-runtime.json")'
  !insertmacro KT_RUN "before-install"
  StrCpy $KtOpen ""
  ${If} ${Silent}
    !insertmacro KT_ASK "close-open"
    !insertmacro KT_LOG
  ${Else}
    !insertmacro KT_ASK "open"
    ${If} $R7 != ""
      StrCpy $KtOpen "$(ktOpenAtInstall)"
    ${EndIf}
  ${EndIf}
  ; The archive of the version before has another name.
  Delete "$INSTDIR\bundled-release\kohakuterrarium-*.tar.zst"
  Delete "$INSTDIR\bundled-release\kohakuterrarium-*.tar.zst.manifest.json"
  !insertmacro KT_BAR 1
!macroend

; Names the publisher in the list of apps, and starts those again that ran before the files
; were replaced. bundle.publisher would also name the registry key that remembers the folder.
!macro NSIS_HOOK_POSTINSTALL
  !insertmacro KT_BAR 0
  StrCpy $KtDone "$(MUI_TEXT_FINISH_SUBTITLE)"
  WriteRegStr SHCTX "${UNINSTKEY}" "Publisher" "Kohaku-Lab"
  ReadRegDWORD $R8 SHCTX "${UNINSTKEY}" "EstimatedSize"
  IntOp $R8 $R8 + ${KT_UNPACKED_KB}
  WriteRegDWORD SHCTX "${UNINSTKEY}" "EstimatedSize" $R8
  ; The uninstaller asks for the language where setup had no window that kept it.
  WriteRegStr HKCU "${MANUPRODUCTKEY}" "Installer Language" $LANGUAGE
  ; What `winget uninstall` runs; without it winget opens the window of the uninstaller and says that it is done.
  WriteRegStr SHCTX "${UNINSTKEY}" "QuietUninstallString" "$\"$INSTDIR\uninstall.exe$\" /S"
  !insertmacro KT_RUN "after-install"
  !insertmacro KT_START_WORKERS
  StrCpy $KtFinish "$(MUI_TEXT_FINISH_INFO_TEXT)"
  ${If} ${FileExists} "$PLUGINSDIR\kt-servers.txt"
    DetailPrint "$(ktServerStarts)"
    StrCpy $R7 "$(ktServerStays)"
    System::Call 'kernel32::SetEnvironmentVariable(t "KT_SERVER_STAYS", t R7)'
    !insertmacro KT_ASK "start-servers"
    ${If} $R7 != ""
      DetailPrint "$R7"
      StrCpy $KtFinish "$(ktInstalled)"
    ${EndIf}
    !insertmacro KT_LOG
  ${EndIf}
!macroend

; Asks before anything is removed while a person still has KT open in a terminal, and ends that KT when they go on.
; Without windows it is ended at once, unless another KT takes the place of this one.
!macro NSIS_HOOK_PREUNINSTALL
  StrCpy $KtReplaced 0
  ${GetParameters} $R8
  ClearErrors
  ${GetOptions} $R8 "/KTREPLACED" $R7
  ${IfNot} ${Errors}
    StrCpy $KtReplaced 1
  ${EndIf}
  System::Call 'kernel32::OpenMutexW(i 0x100000, i 0, w "${KT_REPLACING}") p .R8'
  ${If} $R8 P<> 0
    StrCpy $KtReplaced 1
    System::Call 'kernel32::CloseHandle(p R8)'
  ${EndIf}
  StrCpy $KtDone "$(MUI_UNTEXT_FINISH_SUBTITLE)"
  ReadRegStr $KtAppStart HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "${PRODUCTNAME}"
  ${If} $UpdateMode <> 1
  ${AndIf} $PassiveMode <> 1
  ${AndIfNot} ${Silent}
    ${Do}
      !insertmacro KT_ASK "open"
      ${If} $R7 == ""
        ${ExitDo}
      ${EndIf}
      ; MB_CANCELTRYCONTINUE | MB_ICONEXCLAMATION
      StrCpy $R7 "$(ktOpenAtRemoval)"
      System::Call 'user32::MessageBoxW(p $HWNDPARENT, w R7, w "${PRODUCTNAME}", i 0x36) i .R8'
      ${If} $R8 = 11 ; Continue
        !insertmacro KT_RUN "close-open"
        ${ExitDo}
      ${ElseIf} $R8 <> 10 ; Try Again
        Abort "$(ktNothingRemoved)"
      ${EndIf}
    ${Loop}
  ${ElseIf} $UpdateMode <> 1
  ${AndIf} $KtReplaced <> 1
    !insertmacro KT_RUN "close-open"
  ${EndIf}
  !insertmacro KT_SAY_WAIT
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  !insertmacro KT_RUN "before"
  ${If} $KtReplaced = 1
    !insertmacro KT_RUN "end-server"
  ${ElseIf} $UpdateMode <> 1
    !insertmacro KT_RUN "leave"
  ${EndIf}
!macroend

; Removes what the app wrote outside its install folder when the user switched it on.
!macro NSIS_HOOK_POSTUNINSTALL
  DeleteRegKey HKCU "Software\Classes\Directory\shell\KohakuTerrarium"
  DeleteRegKey HKCU "Software\Classes\Directory\Background\shell\KohakuTerrarium"
  ${If} $KtReplaced = 1
    !insertmacro KT_RUN "replaced"
    ${If} $KtAppStart != ""
      WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "${PRODUCTNAME}" "$KtAppStart"
    ${EndIf}
  ${ElseIf} $UpdateMode <> 1
    !insertmacro KT_ASK "removed"
    ${If} $R7 != ""
      DetailPrint "$(ktDeletedLater)"
    ${EndIf}
    ReadEnvStr $R7 KT_CONFIG_DIR
    ${If} $R7 == ""
      StrCpy $R7 "$PROFILE\.kohakuterrarium"
    ${EndIf}
    ${If} ${FileExists} "$R7\*.*"
      StrCpy $KtDone "$(ktStays)"
      DetailPrint "$KtDone"
    ${EndIf}
    SendMessage ${HWND_BROADCAST} ${WM_SETTINGCHANGE} 0 "STR:Environment" /TIMEOUT=1000
    SetOutPath "$TEMP"
    RMDir "$INSTDIR"
  ${EndIf}
!macroend
