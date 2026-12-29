"""openDC launcher: the network door of the Membros service (backend/members.js), run with the server's own Python.

The Windows firewall lets the server's python.exe in (the game's ports work from the other computers), but not always
the launcher (user 2026-12-28 21:11: a Linux launcher got no answer from the notebook's launcher on 11098, and the LAN
search showed it as "servidor sem launcher"). So this process, the same python.exe, opens the doors on the network and
hands each request to the launcher on the loopback:
- TCP MEMBER_PORT (0.0.0.0): an HTTP request (POST /odc, JSON) -> the launcher's 127.0.0.1:INNER with the header
  X-ODC-Peer: <the caller's address> (the launcher trusts it only from the loopback); the answer back as it came.
- UDP DISCOVERY_PORT: "ODC?" (backend/lan.js) -> POST /lan to the launcher -> its JSON back to the asker (nothing when
  the launcher says null: its server is off, or it plays on another computer).
It ends when its stdin closes (the launcher is gone).

    python -I odc_relay.py MEMBER_PORT DISCOVERY_PORT INNER_PORT
"""
import asyncio
import json
import os
import sys
import threading

MAX_BODY = 32 * 1024 * 1024
MAX_HEAD = 16 * 1024


def watch_parent():
    try:
        while sys.stdin.buffer.read(1024):
            pass
    except Exception:
        pass
    os._exit(0)


async def ask_inner(inner, path, body, peer):
    r, w = await asyncio.wait_for(asyncio.open_connection('127.0.0.1', inner), 5)
    try:
        head = (f'POST {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nX-ODC-Peer: {peer}\r\n'
                f'Content-Length: {len(body)}\r\nConnection: close\r\n\r\n').encode('ascii')
        w.write(head + body)
        await w.drain()
        return await asyncio.wait_for(r.read(), 180)
    finally:
        w.close()


async def tcp_client(reader, writer, inner):
    peer = (writer.get_extra_info('peername') or ('0.0.0.0',))[0]
    try:
        head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 15)
        if len(head) > MAX_HEAD:
            return
        lines = head.decode('latin-1').split('\r\n')
        method, path = (lines[0].split(' ') + ['', ''])[:2]
        size = 0
        for line in lines[1:]:
            k, _, v = line.partition(':')
            if k.strip().lower() == 'content-length':
                size = int(v.strip() or 0)
        if method != 'POST' or path != '/odc' or not 0 <= size <= MAX_BODY:
            writer.write(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            return
        body = await asyncio.wait_for(reader.readexactly(size), 120)
        writer.write(await ask_inner(inner, '/odc', body, peer))
        await writer.drain()
    except Exception:
        try:
            msg = b'{"error":"host_relay"}'
            writer.write(b'HTTP/1.1 502 Bad Gateway\r\nContent-Type: application/json\r\nContent-Length: %d\r\n'
                         b'Connection: close\r\n\r\n%s' % (len(msg), msg))
        except Exception:
            pass
    finally:
        try:
            await writer.drain()
            writer.close()
        except Exception:
            pass


class Discovery(asyncio.DatagramProtocol):
    def __init__(self, inner):
        self.inner = inner
        self.t = None

    def connection_made(self, transport):
        self.t = transport

    def datagram_received(self, data, addr):
        if data.decode('utf-8', 'replace').strip() == 'ODC?':
            asyncio.ensure_future(self.answer(addr))

    async def answer(self, addr):
        try:
            raw = await ask_inner(self.inner, '/lan', b'{}', addr[0])
            body = raw.split(b'\r\n\r\n', 1)[1] if b'\r\n\r\n' in raw else b''
            info = json.loads(body.decode('utf-8') or 'null')
            if info:
                self.t.sendto(json.dumps(info).encode('utf-8'), addr)
        except Exception:
            pass


async def main(member, disco, inner):
    server = await asyncio.start_server(lambda r, w: tcp_client(r, w, inner), '0.0.0.0', member)
    loop = asyncio.get_running_loop()
    try:
        await loop.create_datagram_endpoint(lambda: Discovery(inner), local_addr=('0.0.0.0', disco))
    except OSError as e:
        print(f'relay: discovery port {disco}: {e}', file=sys.stderr, flush=True)
    print(f'relay: listening on {member} (tcp), {disco} (udp) -> 127.0.0.1:{inner}', file=sys.stderr, flush=True)
    async with server:
        await server.serve_forever()


if __name__ == '__main__':
    threading.Thread(target=watch_parent, daemon=True).start()
    m, d, i = (int(x) for x in sys.argv[1:4])
    try:
        asyncio.run(main(m, d, i))
    except OSError as e:
        print(f'relay: {e}', file=sys.stderr, flush=True)
        sys.exit(2)
