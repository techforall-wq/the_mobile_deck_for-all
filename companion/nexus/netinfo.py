"""Adresses IP locales et état du PC (CPU / RAM) sans dépendance externe."""
import ctypes
import ipaddress
import platform
import socket
import sys


def lan_ips():
    ips = set()
    for probe in ("10.255.255.255", "192.168.255.255", "8.8.8.8"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((probe, 1))  # aucun paquet n'est envoyé (UDP non connecté)
            ips.add(s.getsockname()[0])
            s.close()
        except OSError:
            pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    good = []
    for ip in ips:
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if a.is_loopback or a.is_link_local or a.is_unspecified:
            continue
        good.append(ip)
    # Les réseaux privés domestiques (192.168.x.x) en premier
    good.sort(key=lambda x: (not x.startswith("192.168."), not ipaddress.ip_address(x).is_private, x))
    return good


def hostname():
    return socket.gethostname()


class SysStats:
    """CPU et RAM sous Windows via kernel32 (GetSystemTimes / GlobalMemoryStatusEx)."""
    def __init__(self):
        self._prev = None

    def os_name(self):
        return f"{platform.system()} {platform.release()}"

    def sample(self):
        if sys.platform != "win32":
            return {"cpu": None, "mem": None}
        k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]

        class FILETIME(ctypes.Structure):
            _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]

        class MEMSTAT(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32),
                        ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64),
                        ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64),
                        ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64),
                        ("ullAvailExtendedVirtual", ctypes.c_uint64)]
        cpu = None
        idle, kern, user = FILETIME(), FILETIME(), FILETIME()
        if k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
            v = lambda f: (f.hi << 32) | f.lo
            cur = (v(idle), v(kern), v(user))
            if self._prev:
                di, dk, du = (c - p for c, p in zip(cur, self._prev))
                total = dk + du
                if total > 0:
                    cpu = round(100 * (total - di) / total)
            self._prev = cur
        m = MEMSTAT()
        m.dwLength = ctypes.sizeof(MEMSTAT)
        mem = m.dwMemoryLoad if k32.GlobalMemoryStatusEx(ctypes.byref(m)) else None
        return {"cpu": cpu, "mem": mem}
