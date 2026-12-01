
# ==========================================================================
# Systeemvak (rechtsonder bij het pijltje in de taakbalk) en eigen meldingen.
# Alleen Windows; werkt met de ingebouwde Windows-functies (geen PowerShell).
# ==========================================================================

class Systeemvak:
    """Een pictogram in het systeemvak, met een menu en meldingen waarop je kunt klikken."""
    WM_USER = 0x0400
    BERICHT = WM_USER + 20          # berichten van het pictogram
    NIN_BALLOONUSERCLICK = WM_USER + 5
    WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP = 0x0202, 0x0203, 0x0205
    WM_DESTROY, WM_CLOSE, WM_COMMAND, WM_NULL = 0x0002, 0x0010, 0x0111, 0x0000
    NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
    NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x1, 0x2, 0x4, 0x10
    NIIF_INFO, NIIF_USER, NIIF_LARGE_ICON = 0x1, 0x4, 0x20
    MENU_OPEN, MENU_STOP = 1001, 1002

    def __init__(self, tip, bij_openen, bij_stoppen, bij_klik_melding):
        self.tip = tip[:120]
        self.bij_openen, self.bij_stoppen, self.bij_klik_melding = bij_openen, bij_stoppen, bij_klik_melding
        self.hwnd = None
        self.icoon = None
        self.laatste_doel = None
        self.klaar = threading.Event()
        self.werkt = False
        self.menu_teksten = ("Openen", "Helemaal afsluiten")

    # ---- starten in een eigen draad met een eigen berichtenlus
    def start(self):
        if not sys.platform.startswith("win"):
            return False
        threading.Thread(target=self._draai, daemon=True, name="systeemvak").start()
        self.klaar.wait(5)
        return self.werkt

    def _draai(self):
        try:
            self._maak()
        except Exception:
            LOG.exception("Systeemvak kon niet starten")
            self.klaar.set()
            return
        msg = wintypes.MSG()
        while self.u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            self.u32.TranslateMessage(ctypes.byref(msg))
            self.u32.DispatchMessageW(ctypes.byref(msg))

    def _maak(self):
        global wintypes
        import ctypes.wintypes as wintypes
        u32, sh, k32 = ctypes.windll.user32, ctypes.windll.shell32, ctypes.windll.kernel32
        self.u32, self.sh = u32, sh
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        u32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u32.DefWindowProcW.restype = LRESULT
        u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        u32.CreateWindowExW.restype = wintypes.HWND
        u32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
        u32.RegisterWindowMessageW.restype = wintypes.UINT
        u32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.LPVOID]
        u32.TrackPopupMenu.restype = ctypes.c_int
        u32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
        u32.CreatePopupMenu.restype = wintypes.HMENU
        u32.DestroyMenu.argtypes = [wintypes.HMENU]
        u32.SetForegroundWindow.argtypes = [wintypes.HWND]
        u32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        u32.PostQuitMessage.argtypes = [ctypes.c_int]
        u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        u32.LoadIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPVOID]
        u32.LoadIconW.restype = wintypes.HICON
        k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        k32.GetModuleHandleW.restype = wintypes.HMODULE
        sh.ExtractIconExW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.HICON), ctypes.POINTER(wintypes.HICON), wintypes.UINT]

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

        class NOTIFYICONDATAW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
                        ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON), ("szTip", wintypes.WCHAR * 128),
                        ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256),
                        ("uTimeout", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                        ("guidItem", GUID), ("hBalloonIcon", wintypes.HICON)]
        self.NID = NOTIFYICONDATAW
        sh.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
        sh.Shell_NotifyIconW.restype = wintypes.BOOL

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                        ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE),
                        ("hbrBackground", wintypes.HBRUSH), ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]
        u32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]

        self.taakbalk_terug = u32.RegisterWindowMessageW("TaskbarCreated")
        self._proc = WNDPROC(self._venster_proc)        # bewaren, anders ruimt Python hem op
        hinst = k32.GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.lpszClassName = "NieuwsVoorIedereenSysteemvak"
        u32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = u32.CreateWindowExW(0, wc.lpszClassName, "Nieuws voor Iedereen", 0, 0, 0, 0, 0, None, None, hinst, None)
        # het pictogram van de app zelf
        groot, klein = wintypes.HICON(), wintypes.HICON()
        if getattr(sys, "frozen", False) and sh.ExtractIconExW(sys.executable, 0, ctypes.byref(groot), ctypes.byref(klein), 1) and klein.value:
            self.icoon, self.groot_icoon = klein, groot
        else:
            self.icoon = self.groot_icoon = wintypes.HICON(u32.LoadIconW(None, ctypes.c_void_p(32512)))
        self._voeg_toe()
        self.werkt = True
        self.klaar.set()

    def _nid(self):
        n = self.NID()
        n.cbSize = ctypes.sizeof(self.NID)
        n.hWnd = self.hwnd
        n.uID = 1
        return n

    def _voeg_toe(self):
        n = self._nid()
        n.uFlags = self.NIF_MESSAGE | self.NIF_ICON | self.NIF_TIP
        n.uCallbackMessage = self.BERICHT
        n.hIcon = self.icoon
        n.szTip = self.tip
        self.sh.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(n))

    def _venster_proc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == self.BERICHT:
                gebeurtenis = lparam & 0xFFFF
                if gebeurtenis == self.WM_LBUTTONUP:
                    nu = time.time()
                    if nu - getattr(self, "_laatst_open", 0) > 1.5:      # een dubbelklik telt als één keer
                        self._laatst_open = nu
                        threading.Thread(target=self._veilig, args=(self.bij_openen,), daemon=True).start()
                elif gebeurtenis == self.WM_RBUTTONUP:
                    self._menu()
                elif gebeurtenis == self.NIN_BALLOONUSERCLICK:
                    doel = self.laatste_doel
                    threading.Thread(target=self._veilig, args=(self.bij_klik_melding, doel), daemon=True).start()
                return 0
            if msg == self.taakbalk_terug:          # Verkenner is opnieuw gestart: pictogram terugzetten
                self._voeg_toe()
                return 0
            if msg == self.WM_DESTROY:
                n = self._nid()
                self.sh.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(n))
                self.u32.PostQuitMessage(0)
                return 0
        except Exception:
            LOG.exception("Fout in het systeemvak")
        return self.u32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _menu(self):
        u32 = self.u32
        menu = u32.CreatePopupMenu()
        u32.AppendMenuW(menu, 0, self.MENU_OPEN, self.menu_teksten[0])
        u32.AppendMenuW(menu, 0x800, 0, None)                      # scheidingslijn
        u32.AppendMenuW(menu, 0, self.MENU_STOP, self.menu_teksten[1])
        pt = wintypes.POINT()
        u32.GetCursorPos(ctypes.byref(pt))
        u32.SetForegroundWindow(self.hwnd)
        keuze = u32.TrackPopupMenu(menu, 0x0100 | 0x0002 | 0x0080, pt.x, pt.y, 0, self.hwnd, None)   # RETURNCMD|RIGHTBUTTON|NONOTIFY
        u32.PostMessageW(self.hwnd, self.WM_NULL, 0, 0)
        u32.DestroyMenu(menu)
        if keuze == self.MENU_OPEN:
            threading.Thread(target=self._veilig, args=(self.bij_openen,), daemon=True).start()
        elif keuze == self.MENU_STOP:
            threading.Thread(target=self._veilig, args=(self.bij_stoppen,), daemon=True).start()

    @staticmethod
    def _veilig(fn, *args):
        try:
            fn(*args)
        except Exception:
            LOG.exception("Actie vanuit het systeemvak mislukte")

    # ---- van buitenaf te gebruiken
    def melding(self, titel, tekst, doel=None):
        """Toont een melding van de app zelf. Klikt iemand erop, dan wordt `doel` geopend."""
        if not self.werkt:
            return False
        self.laatste_doel = doel
        n = self._nid()
        n.uFlags = self.NIF_INFO
        n.szInfoTitle = (titel or "")[:63]
        n.szInfo = (tekst or " ")[:255]
        n.dwInfoFlags = self.NIIF_USER | self.NIIF_LARGE_ICON
        n.hBalloonIcon = self.groot_icoon
        return bool(self.sh.Shell_NotifyIconW(self.NIM_MODIFY, ctypes.byref(n)))

    def zet_tip(self, tip, menu_teksten=None):
        self.tip = tip[:120]
        if menu_teksten:
            self.menu_teksten = menu_teksten
        if self.werkt:
            n = self._nid()
            n.uFlags = self.NIF_TIP
            n.szTip = self.tip
            self.sh.Shell_NotifyIconW(self.NIM_MODIFY, ctypes.byref(n))

    def stop(self):
        if self.werkt and self.hwnd:
            self.werkt = False
            try:
                self.u32.PostMessageW(self.hwnd, self.WM_CLOSE, 0, 0)
            except Exception:
                pass


SYSTEEMVAK = {"vak": None}
