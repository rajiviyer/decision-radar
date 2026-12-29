import http.client
import ipaddress
import json
import socket
import ssl
from urllib.parse import urlsplit
from .core import Value, now


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, port, address):
        super().__init__(host, port, timeout=8, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        sock = socket.create_connection((self.address, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def fetch(url, allowlist):
    result = {"source_url": url, "fetched_at": now(), "status": "error", "value": None}
    try:
        p = urlsplit(url)
        if url not in allowlist or p.scheme != 'https' or not p.hostname or p.username or p.password or p.fragment or p.query:
            raise ValueError('Source is not an approved HTTPS URL')
        port = p.port or 443
        addresses = {info[4][0] for info in socket.getaddrinfo(p.hostname, port, type=socket.SOCK_STREAM)}
        if not addresses or any(not ipaddress.ip_address(ip).is_global for ip in addresses):
            raise ValueError('Source resolves to a non-public address')
        conn = PinnedHTTPS(p.hostname, port, sorted(addresses)[0])
        try:
            path = p.path or '/'
            if p.query:
                path += '?' + p.query
            conn.request('GET', path, headers={'Accept': 'application/json', 'User-Agent': 'DecisionRadar/0.1'})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f'Source returned HTTP {response.status}; redirects are not followed')
            if response.getheader('Content-Type', '').split(';')[0].strip().lower() != 'application/json':
                raise ValueError('Source did not return application/json')
            raw = response.read(65537)
            if len(raw) > 65536:
                raise ValueError('Source response exceeded the size limit')
            body = json.loads(raw)
            value = Value.model_validate(body['price']).model_dump()
            result.update(status='ok', http_status=200, value=value, excerpt=json.dumps({'price':value}), extraction_method='JSON price object')
        finally:
            conn.close()
    except ValueError as e:
        result['error'] = f'SOURCE_UNAVAILABLE: {e}. Check the source or retry later; the baseline was not changed.'
    except Exception:
        result['error'] = 'SOURCE_UNAVAILABLE: Could not retrieve or interpret the source. Check the source or retry later; the baseline was not changed.'
    return result

