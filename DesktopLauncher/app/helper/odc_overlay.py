"""openDC Launcher: where the game's window is (Windows; Linux: X11 / XWayland, main_x11), for the bots tab over its left side (backend/overlay.js).

Runs until the launcher stops it; every 0.25 s it looks for the visible top-level window of DriftCity.exe and prints a
JSON line when something changed: {"x", "y", "w", "h"} of its client area in physical screen pixels (this process is
per-monitor DPI aware), "fg" (it is the foreground
window), "min" (minimized); {"none": true} without one. Only the Win32 API (user32 / kernel32 by ctypes).
"""
import ctypes
import ctypes.wintypes as W
import json
import re
import os
import sys
import time

NAMES = {'driftcity.exe', 'driftcityus.exe'}
TITLE = re.compile(r'^Drift City v\d')
LAUNCHER_PID = int(os.environ.get('ODC_LAUNCHER_PID', '0') or 0)     # backend/overlay.js: its own windows


def main_x11():
    """Linux: the game runs in Proton / Wine, an X11 window (XWayland on a Wayland desktop) whose WM_CLASS is the exe's
    name; libX11 by ctypes (on every desktop distro). The same JSON lines as on Windows, in X11 root pixels."""
    import ctypes.util
    name = ctypes.util.find_library('X11') or 'libX11.so.6'
    try:
        x = ctypes.cdll.LoadLibrary(name)
    except OSError:
        print(json.dumps({'none': True, 'os': 'no libX11'}), flush=True)
        return
    ul, vp, ci = ctypes.c_ulong, ctypes.c_void_p, ctypes.c_int
    x.XOpenDisplay.restype = vp
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    dpy = x.XOpenDisplay(None)
    if not dpy:
        print(json.dumps({'none': True, 'os': 'no display'}), flush=True)
        return

    class ClassHint(ctypes.Structure):
        _fields_ = [('res_name', ctypes.c_void_p), ('res_class', ctypes.c_void_p)]    # freed with XFree

    class Attrs(ctypes.Structure):
        _fields_ = [('x', ci), ('y', ci), ('width', ci), ('height', ci), ('border_width', ci), ('depth', ci),
                    ('visual', vp), ('root', ul), ('c_class', ci), ('bit_gravity', ci), ('win_gravity', ci),
                    ('backing_store', ci), ('backing_planes', ul), ('backing_pixel', ul), ('save_under', ci),
                    ('colormap', ul), ('map_installed', ci), ('map_state', ci), ('all_event_masks', ctypes.c_long),
                    ('your_event_mask', ctypes.c_long), ('do_not_propagate_mask', ctypes.c_long),
                    ('override_redirect', ci), ('screen', vp)]

    handler_t = ctypes.CFUNCTYPE(ci, vp, vp)
    ignore = handler_t(lambda d, e: 0)          # a window gone between two calls: no abort
    x.XSetErrorHandler(ignore)
    x.XDefaultRootWindow.restype = ul
    x.XDefaultRootWindow.argtypes = [vp]
    x.XQueryTree.argtypes = [vp, ul, ctypes.POINTER(ul), ctypes.POINTER(ul), ctypes.POINTER(ctypes.POINTER(ul)),
                             ctypes.POINTER(ctypes.c_uint)]
    x.XGetClassHint.argtypes = [vp, ul, ctypes.POINTER(ClassHint)]
    x.XGetWindowAttributes.argtypes = [vp, ul, ctypes.POINTER(Attrs)]
    x.XTranslateCoordinates.argtypes = [vp, ul, ul, ci, ci, ctypes.POINTER(ci), ctypes.POINTER(ci), ctypes.POINTER(ul)]
    x.XInternAtom.restype = ul
    x.XInternAtom.argtypes = [vp, ctypes.c_char_p, ci]
    x.XGetWindowProperty.argtypes = [vp, ul, ul, ctypes.c_long, ctypes.c_long, ci, ul, ctypes.POINTER(ul),
                                     ctypes.POINTER(ci), ctypes.POINTER(ul), ctypes.POINTER(ul),
                                     ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte))]
    x.XFree.argtypes = [vp]
    root = x.XDefaultRootWindow(dpy)
    active_atom = x.XInternAtom(dpy, b'_NET_ACTIVE_WINDOW', 0)

    def children(w):
        r, p, n = ul(), ul(), ctypes.c_uint()
        kids = ctypes.POINTER(ul)()
        if not x.XQueryTree(dpy, w, ctypes.byref(r), ctypes.byref(p), ctypes.byref(kids), ctypes.byref(n)):
            return []
        out = [kids[i] for i in range(n.value)]
        if kids:
            x.XFree(kids)
        return out

    x.XFetchName.argtypes = [vp, ul, ctypes.POINTER(vp)]
    utf8 = x.XInternAtom(dpy, b'UTF8_STRING', 0)
    net_name = x.XInternAtom(dpy, b'_NET_WM_NAME', 0)

    def title(w):
        t, f, n, after = ul(), ci(), ul(), ul()
        data = ctypes.POINTER(ctypes.c_ubyte)()
        if x.XGetWindowProperty(dpy, w, net_name, 0, 256, 0, utf8, ctypes.byref(t), ctypes.byref(f), ctypes.byref(n),
                                ctypes.byref(after), ctypes.byref(data)) == 0 and data:
            got = ctypes.string_at(data, n.value).decode('utf-8', 'replace')
            x.XFree(data)
            if got:
                return got
        p = vp()
        if x.XFetchName(dpy, w, ctypes.byref(p)) and p.value:
            got = ctypes.string_at(p.value).decode('latin-1')
            x.XFree(p)
            return got
        return ''

    seen = {}

    def is_game(w):
        # the exe's name in WM_CLASS (Wine), or the game's own title "Drift City v0.77a (US)" (Proton may name the class
        # steam_app_..., user 2026-12-28 21:22: no bots tab on Linux)
        h = ClassHint()
        names = set()
        if x.XGetClassHint(dpy, w, ctypes.byref(h)):
            for ptr in (h.res_name, h.res_class):
                if ptr:
                    names.add(ctypes.string_at(ptr).decode('latin-1').lower())
                    x.XFree(ptr)
        if names & NAMES:
            return True
        tt = title(w)
        if TITLE.match(tt):
            return True
        if names or tt:
            seen[w] = (sorted(names), tt[:60])
        return False

    def attrs(w):
        a = Attrs()
        return a if x.XGetWindowAttributes(dpy, w, ctypes.byref(a)) else None

    def find():
        best = []
        stack = [(c, 1) for c in children(root)]
        while stack:
            w, depth = stack.pop()
            if is_game(w):
                a = attrs(w)
                if a is not None and a.width * a.height > 64:
                    best.append((a.width * a.height, w))
                continue
            if depth < 3:
                stack.extend((c, depth + 1) for c in children(w))
        return max(best)[1] if best else None

    def active():
        t, f, n, after = ul(), ci(), ul(), ul()
        data = ctypes.POINTER(ctypes.c_ubyte)()
        if x.XGetWindowProperty(dpy, root, active_atom, 0, 1, 0, 0, ctypes.byref(t), ctypes.byref(f), ctypes.byref(n),
                                ctypes.byref(after), ctypes.byref(data)) != 0 or not data:
            return 0
        got = ctypes.cast(data, ctypes.POINTER(ul))[0] if n.value else 0
        x.XFree(data)
        return got

    pid_atom = x.XInternAtom(dpy, b'_NET_WM_PID', 0)

    def pid_of(w):
        """_NET_WM_PID of w or of the window it sits in (a WM frame has none)."""
        for _ in range(4):
            t, f, n, after = ul(), ci(), ul(), ul()
            data = ctypes.POINTER(ctypes.c_ubyte)()
            if x.XGetWindowProperty(dpy, w, pid_atom, 0, 1, 0, 0, ctypes.byref(t), ctypes.byref(f), ctypes.byref(n),
                                    ctypes.byref(after), ctypes.byref(data)) == 0 and data:
                got = ctypes.cast(data, ctypes.POINTER(ul))[0] if n.value else 0
                x.XFree(data)
                if got:
                    return got
            kids = children(w)
            if len(kids) != 1:
                return 0
            w = kids[0]
        return 0

    def related(a, b):
        """b is a or one of its ancestors / descendants (the WM frame around the game's window, or a child of it)."""
        if not a or not b:
            return False
        if a == b:
            return True
        for w0, w1 in ((a, b), (b, a)):
            w = w0
            for _ in range(6):
                r, p, n = ul(), ul(), ctypes.c_uint()
                kids = ctypes.POINTER(ul)()
                if not x.XQueryTree(dpy, w, ctypes.byref(r), ctypes.byref(p), ctypes.byref(kids), ctypes.byref(n)):
                    break
                if kids:
                    x.XFree(kids)
                w = p.value
                if w == w1:
                    return True
                if not w or w == root:
                    break
        return False

    # the tab over a fullscreen game (user 2026-12-28 21:51: "somente em tela cheia no linux nao esta aparecendo"): a
    # window manager keeps an active fullscreen window above every managed one, "always on top" too (KWin's active
    # layer). backend/overlay.js sends the tab's X window id on stdin ({"unmanage": xid}) before it is first shown: it is
    # made override-redirect (the window manager leaves it alone: above all, no frame), and raised while it is mapped.
    class SetAttrs(ctypes.Structure):
        _fields_ = [('background_pixmap', ul), ('background_pixel', ul), ('border_pixmap', ul), ('border_pixel', ul),
                    ('bit_gravity', ci), ('win_gravity', ci), ('backing_store', ci), ('backing_planes', ul),
                    ('backing_pixel', ul), ('save_under', ci), ('event_mask', ctypes.c_long),
                    ('do_not_propagate_mask', ctypes.c_long), ('override_redirect', ci), ('colormap', ul), ('cursor', ul)]
    x.XChangeWindowAttributes.argtypes = [vp, ul, ul, ctypes.POINTER(SetAttrs)]
    x.XRaiseWindow.argtypes = [vp, ul]
    x.XFlush.argtypes = [vp]
    CW_OVERRIDE_REDIRECT = 1 << 9
    import queue
    import threading
    orders, tabs = queue.Queue(), set()

    def read_orders():
        for line in sys.stdin:
            try:
                orders.put(json.loads(line))
            except ValueError:
                pass
    threading.Thread(target=read_orders, daemon=True).start()

    def unmanage(xid):
        sa = SetAttrs()
        sa.override_redirect = 1
        x.XChangeWindowAttributes(dpy, xid, CW_OVERRIDE_REDIRECT, ctypes.byref(sa))
        x.XFlush(dpy)
        a = attrs(xid)
        print(json.dumps({'debug': 'tab unmanaged', 'xid': xid, 'ok': bool(a and a.override_redirect)}), flush=True)

    last, game, k = None, None, 0
    while True:
        while not orders.empty():
            o = orders.get()
            if isinstance(o, dict) and int(o.get('unmanage') or 0) > 0:
                tabs.add(int(o['unmanage']))
                unmanage(int(o['unmanage']))
        if k % 4 == 0:                              # once a second: the tab above the game again
            for t in list(tabs):
                ta = attrs(t)
                if ta is None:
                    tabs.discard(t)
                elif ta.map_state == 2:
                    x.XRaiseWindow(dpy, t)
            if tabs:
                x.XFlush(dpy)
        if game is None or attrs(game) is None or k % 8 == 0:
            game = find()                           # (again every 2 s: the client can make a new window)
        k += 1
        a = attrs(game) if game else None
        if a is None:
            out = {'none': True}
            if k == 20:                             # 5 s without the game's window: what is there (launcher.log)
                drift = [v for v in seen.values() if 'drift' in (' '.join(v[0]) + v[1]).lower()]
                print(json.dumps({'debug': 'no game window', 'drift': drift[:6], 'windows': len(seen)}), flush=True)
        else:
            ox, oy, child = ci(), ci(), ul()
            x.XTranslateCoordinates(dpy, game, root, 0, 0, ctypes.byref(ox), ctypes.byref(oy), ctypes.byref(child))
            act = active()                          # 0: a window manager without _NET_ACTIVE_WINDOW: take it as in front
            # in front: the game, or one of the launcher's own windows (the tab itself: once shown and clicked it is the
            # active one; it hid again, then the game came back: the tab blinked, user 2026-12-28 21:35)
            out = {'x': ox.value, 'y': oy.value, 'w': a.width, 'h': a.height,
                   'fg': not act or related(game, act) or (LAUNCHER_PID and pid_of(act) == LAUNCHER_PID),
                   'min': a.map_state != 2}         # IsViewable
        if out != last:
            last = out
            try:
                print(json.dumps(out), flush=True)
            except OSError:
                return
        time.sleep(0.25)


def main():
    if os.name != 'nt':
        if sys.platform.startswith('linux'):
            return main_x11()
        print(json.dumps({'none': True, 'os': os.name}), flush=True)
        return
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    # Per-monitor DPI aware: the rect in real screen pixels, which backend/overlay.js turns into Electron's (DIP) with
    # screen.screenToDipRect. Unaware (as before), Windows gave this process the game window scaled down by the display
    # scale and the launcher scaled it down again: right with the game at 0, 0 (fullscreen), a windowed game's tab
    # slid off its left edge the further right the window was (user 2026-12-13 18:40).
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))     # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)              # PROCESS_PER_MONITOR_DPI_AWARE (8.1)
        except (AttributeError, OSError):
            user32.SetProcessDPIAware()
    proc = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    exes = {}

    def exe_of(pid):
        if pid in exes:
            return exes[pid]
        name = ''
        h = kernel32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            buf = ctypes.create_unicode_buffer(1024)
            n = W.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                name = os.path.basename(buf.value).lower()
            kernel32.CloseHandle(h)
        exes[pid] = name
        return name

    def find():
        best = []

        def cb(h, _l):
            if user32.IsWindowVisible(h):
                pid = W.DWORD()
                user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                if exe_of(pid.value) in NAMES:
                    r = W.RECT()
                    user32.GetClientRect(h, ctypes.byref(r))
                    best.append((r.right * r.bottom, h))
            return True
        user32.EnumWindows(proc(cb), 0)
        return max(best)[1] if best else None

    last = None
    while True:
        h = find()
        if not h:
            out = {'none': True}
        else:
            r = W.RECT()
            user32.GetClientRect(h, ctypes.byref(r))
            pt = W.POINT(0, 0)
            user32.ClientToScreen(h, ctypes.byref(pt))
            out = {'x': pt.x, 'y': pt.y, 'w': r.right, 'h': r.bottom, 'fg': user32.GetForegroundWindow() == h,
                   'min': bool(user32.IsIconic(h))}
        if out != last:
            last = out
            try:
                print(json.dumps(out), flush=True)
            except OSError:
                return
        if len(exes) > 500:
            exes.clear()
        time.sleep(0.25)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
