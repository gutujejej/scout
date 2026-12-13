"""Safety checks. A crawler that fetches user-supplied URLs can be abused to
reach private services (SSRF), so we refuse anything that resolves to a
private, loopback, link-local or otherwise reserved address."""
import asyncio
import ipaddress
import socket
from urllib.parse import urlparse


async def is_safe_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        loop = asyncio.get_running_loop()
        infos = await loop.getaddrinfo(parsed.hostname, parsed.port or 80,
                                       type=socket.SOCK_STREAM)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
            return False
    return True
