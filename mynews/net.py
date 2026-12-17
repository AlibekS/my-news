"""Сетевые утилиты: загрузка с лимитом размера и безопасное открытие чужих ссылок.

- get_limited: тело ответа читается потоком и не больше max_bytes — ссылка на огромный
  файл или бесконечный поток не съест память процесса;
- safe_get: редиректы проходятся вручную, и каждый адрес проверяется check_url, чтобы
  внешняя ссылка не увела запрос во внутреннюю сеть (127.0.0.1, 169.254.169.254, 192.168…);
  после соединения проверяется и фактический IP сервера (защита от DNS-rebinding).
"""
from __future__ import annotations

import asyncio
import ipaddress
import socket
import urllib.request
from urllib.parse import urljoin, urlsplit

import httpx

# Многие сайты (в том числе 3DNews) отдают полный текст только «обычному браузеру»:
# незнакомому боту они показывают заглушку или 403.
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
BROWSER_HEADERS = {
    "User-Agent": BROWSER_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru,en;q=0.7",
}

PAGE_MAX_BYTES = 5_000_000      # HTML-страница статьи
FEED_MAX_BYTES = 15_000_000     # RSS-лента
HEAD_MAX_BYTES = 300_000        # начало страницы — для og:image
MAX_REDIRECTS = 5

_DROP_HEADERS = {"content-encoding", "content-length", "transfer-encoding"}


class BadURL(ValueError):
    pass


class TooLarge(ValueError):
    pass


def _bad_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip.split("%")[0])
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved
            or addr.is_multicast or addr.is_unspecified)


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def check_url(url: str) -> str:
    """Разрешаем только обычные публичные http(s)-адреса (не локальную сеть)."""
    p = urlsplit(url.strip())
    if p.scheme not in ("http", "https") or not p.hostname:
        raise BadURL("Нужна ссылка вида https://…")
    try:
        infos = socket.getaddrinfo(p.hostname, None)
    except (socket.gaierror, UnicodeError):
        # За прокси без своего DNS (корпоративная сеть, облако) имя резолвит прокси —
        # локальная проверка невозможна; IP-адрес прямо в ссылке проверяется выше по коду.
        if _uses_proxy(url) and not _is_ip(p.hostname):
            return url.strip()
        raise BadURL("Сайт не найден") from None
    for info in infos:
        if _bad_ip(info[4][0]):
            raise BadURL("Адреса локальной сети открывать нельзя")
    return url.strip()


def _uses_proxy(url: str) -> bool:
    """Идёт ли запрос через прокси (тогда IP соединения — это IP прокси, а не сайта)."""
    proxies = urllib.request.getproxies()
    host = urlsplit(url).hostname or ""
    if urllib.request.proxy_bypass(host):
        return False
    return bool(proxies.get(urlsplit(url).scheme) or proxies.get("all"))


def _peer_ip(response: httpx.Response) -> str | None:
    stream = response.extensions.get("network_stream")
    try:
        addr = stream.get_extra_info("server_addr") if stream else None
    except Exception:  # noqa: BLE001
        return None
    return addr[0] if addr else None


async def get_limited(client: httpx.AsyncClient, url: str, max_bytes: int, *, truncate: bool = True,
                      check_peer: bool = False, **kw) -> httpx.Response:
    """GET, который читает не больше max_bytes тела.

    truncate=True — лишнее отрезается (для HTML этого достаточно), False — TooLarge.
    Возвращает обычный httpx.Response с уже прочитанным телом.
    """
    async with client.stream("GET", url, **kw) as r:
        if check_peer and not _uses_proxy(str(r.url)):
            ip = _peer_ip(r)
            if ip and _bad_ip(ip):
                raise BadURL("Адреса локальной сети открывать нельзя")
        buf = bytearray()
        if not r.is_redirect:
            async for chunk in r.aiter_bytes():
                buf += chunk
                if len(buf) > max_bytes:
                    if not truncate:
                        raise TooLarge(f"ответ больше {max_bytes // 1_000_000} МБ")
                    del buf[max_bytes:]
                    break
        headers = [(k, v) for k, v in r.headers.multi_items() if k.lower() not in _DROP_HEADERS]
        return httpx.Response(r.status_code, headers=headers, content=bytes(buf), request=r.request)


async def safe_get(client: httpx.AsyncClient, url: str, max_bytes: int = PAGE_MAX_BYTES, **kw) -> httpx.Response:
    """GET чужой ссылки: каждый редирект проверяется, тело ограничено по размеру.

    Клиент должен быть создан с follow_redirects=False (редиректы проходим сами).
    """
    for _ in range(MAX_REDIRECTS + 1):
        url = await asyncio.to_thread(check_url, url)
        r = await get_limited(client, url, max_bytes, check_peer=True, follow_redirects=False, **kw)
        if not r.is_redirect:
            return r
        url = urljoin(url, r.headers.get("location", ""))
    raise BadURL("Слишком много перенаправлений")


def browser_client(timeout: float = 15) -> httpx.AsyncClient:
    """Клиент для чтения статей: заголовки браузера, редиректы — через safe_get."""
    return httpx.AsyncClient(headers=BROWSER_HEADERS, timeout=timeout, follow_redirects=False)
