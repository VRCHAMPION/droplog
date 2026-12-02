"""Small Windows network probes. Identifiers and addresses stay out of captures."""

import ctypes as ct
import os
from pathlib import Path
import socket
import subprocess
import sys


class SocketAddress(ct.Structure):
    _fields_ = [("address", ct.c_void_p), ("length", ct.c_int)]


class Gateway(ct.Structure):
    pass


Gateway._fields_ = [
    ("alignment", ct.c_uint64),
    ("next", ct.POINTER(Gateway)),
    ("socket_address", SocketAddress),
]


class Adapter(ct.Structure):
    pass


# Prefix of IP_ADAPTER_ADDRESSES_LH. The alignment union is eight bytes.
Adapter._fields_ = [
    ("alignment", ct.c_uint64),
    ("next", ct.POINTER(Adapter)),
    ("adapter_name", ct.c_void_p),
    ("unicast", ct.c_void_p),
    ("anycast", ct.c_void_p),
    ("multicast", ct.c_void_p),
    ("dns_servers", ct.c_void_p),
    ("dns_suffix", ct.c_void_p),
    ("description", ct.c_void_p),
    ("friendly_name", ct.c_void_p),
    ("physical_address", ct.c_ubyte * 8),
    ("physical_address_length", ct.c_uint32),
    ("flags", ct.c_uint32),
    ("mtu", ct.c_uint32),
    ("interface_type", ct.c_uint32),
    ("operational_status", ct.c_uint32),
    ("ipv6_index", ct.c_uint32),
    ("zone_indices", ct.c_uint32 * 16),
    ("first_prefix", ct.c_void_p),
    ("transmit_speed", ct.c_uint64),
    ("receive_speed", ct.c_uint64),
    ("wins_servers", ct.c_void_p),
    ("first_gateway", ct.POINTER(Gateway)),
]


class WindowsProbes:
    def __init__(self, url):
        if sys.platform != "win32":
            raise SystemExit("Live capture is available on Windows. You can open sample reports on any OS.")
        self.url = url
        self.curl = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
        self.adapter_addresses = ct.WinDLL("iphlpapi").GetAdaptersAddresses
        self.adapter_addresses.argtypes = [
            ct.c_uint32, ct.c_uint32, ct.c_void_p, ct.c_void_p, ct.POINTER(ct.c_uint32)
        ]
        self.adapter_addresses.restype = ct.c_uint32
        icmp = ct.WinDLL("iphlpapi", use_last_error=True)
        self.icmp_open = icmp.IcmpCreateFile
        self.icmp_open.argtypes = []
        self.icmp_open.restype = ct.c_void_p
        self.icmp_close = icmp.IcmpCloseHandle
        self.icmp_close.argtypes = [ct.c_void_p]
        self.icmp_close.restype = ct.c_int
        self.icmp_echo = icmp.IcmpSendEcho
        self.icmp_echo.argtypes = [
            ct.c_void_p, ct.c_uint32, ct.c_void_p, ct.c_uint16, ct.c_void_p,
            ct.c_void_p, ct.c_uint32, ct.c_uint32,
        ]
        self.icmp_echo.restype = ct.c_uint32

    def wifi(self):
        size = ct.c_uint32(15_360)
        # Request gateways and interfaces with no address assigned.
        flags = 0x0080 | 0x0100 | 0x000E
        for _ in range(3):
            buffer = ct.create_string_buffer(size.value)
            result = self.adapter_addresses(0, flags, None, buffer, ct.byref(size))
            if result != 111:
                break
        if result:
            return "unknown", None

        current = ct.cast(buffer, ct.POINTER(Adapter))
        wifi_detected = False
        wifi_up = False
        while current:
            adapter = current.contents
            current = adapter.next
            if adapter.interface_type != 71:  # IF_TYPE_IEEE80211
                continue
            wifi_detected = True
            if adapter.operational_status != 1:  # IfOperStatusUp
                continue
            wifi_up = True
            gateway = adapter.first_gateway
            while gateway:
                peer = gateway.contents.socket_address
                if peer.address and peer.length >= 16:
                    packed = ct.string_at(peer.address, 8)
                    if int.from_bytes(packed[:2], "little") == socket.AF_INET:
                        return "up", packed[4:8]
                gateway = gateway.contents.next
        if wifi_up:
            return "up", None
        return ("down" if wifi_detected else "unknown"), None

    def gateway(self, address):
        if address is None:
            return "skipped"
        handle = self.icmp_open()
        if handle in (None, ct.c_void_p(-1).value):
            return "unknown"
        try:
            reply = ct.create_string_buffer(256)
            ping = ct.create_string_buffer(b"DropLog")
            count = self.icmp_echo(
                handle, int.from_bytes(address, "little"), ping, 7, None,
                reply, len(reply), 850,
            )
            if count:
                # The first DWORD is the address. The second is the IP status.
                return "up" if int.from_bytes(reply[4:8], "little") == 0 else "down"
            error = ct.get_last_error()
            return "down" if 11000 <= error <= 11050 else "unknown"
        finally:
            self.icmp_close(handle)

    def https(self):
        try:
            result = subprocess.run(
                [str(self.curl), "-q", "--silent", "--max-time", "1.8", "--output", "NUL",
                 "--proto", "=https", "--write-out", "%{http_code}", "--url", self.url],
                capture_output=True, text=True, timeout=2.5, check=False,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except FileNotFoundError:
            return "unknown", None
        except subprocess.TimeoutExpired:
            return "down", None
        except OSError:
            return "unknown", None
        if result.returncode != 0:
            return "down", None
        code = result.stdout.strip()
        if code.isascii() and code.isdigit() and 100 <= int(code) <= 599:
            return "up", int(code)
        return "unknown", None
