; Shows the pictures of KT in the size that a window of setup has on this screen: for the setup of the
; desktop app (nsis-hooks.nsh) and for the one of the terminal (packaging/terminal/setup.nsi).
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

; The picture beside the first and the last page.
!macro KT_FIT_SIDE
  ; The size that the first and the last page of MUI give their picture.
  System::Call '*(i 0, i 0, i 109, i 193) p .R3'
  System::Call 'user32::MapDialogRect(p $HWNDPARENT, p R3)'
  System::Call '*$R3(i, i, i .R1, i .R2)'
  System::Free $R3
  !insertmacro KT_FIT "$PLUGINSDIR\modern-wizard.bmp"
!macroend
