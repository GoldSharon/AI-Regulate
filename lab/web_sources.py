import hashlib
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree

import httpx


HOSTS = frozenset({'rbi.org.in','www.rbi.org.in','rbidocs.rbi.org.in','sebi.gov.in','www.sebi.gov.in','irdai.gov.in','www.irdai.gov.in'})


def official_url(raw):
    if not isinstance(raw,str) or len(raw)>2048 or re.search(r'[\s\\\x00-\x1f\x7f]',raw):
        raise ValueError('Enter an official HTTPS regulator URL.')
    parsed = urlsplit(raw)
    if parsed.scheme != 'https' or parsed.netloc.lower() not in HOSTS:
        raise ValueError('Use an HTTPS URL on an RBI, SEBI or IRDAI regulator host.')
    return urlunsplit(('https',parsed.netloc.lower(),parsed.path or '/',parsed.query,''))


def fetch_bytes(url, limit):
    with httpx.Client(timeout=httpx.Timeout(12), follow_redirects=False, trust_env=False,
                      headers={'User-Agent':'ClauseworkLab/1.0 (regulatory publication monitor)'}) as client:
        for _ in range(4):
            with client.stream('GET',official_url(url)) as response:
                if response.is_redirect and 'location' in response.headers:
                    url = official_url(urljoin(url,response.headers['location']))
                    continue
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_bytes(16384):
                    if len(data)+len(chunk)>limit:
                        raise ValueError('Source exceeds the size limit.')
                    data.extend(chunk)
                return bytes(data)
    raise ValueError('Too many redirects.')


class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []; self.href = None; self.title = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.href = dict(attrs).get('href'); self.title = []

    def handle_data(self, text):
        if self.href:
            self.title.append(text)

    def handle_endtag(self, tag):
        if tag == 'a' and self.href:
            self.links.append((self.href,' '.join(self.title))); self.href = None


def publications(url, body):
    stripped = body.lstrip().lower()
    if b'<!entity' in stripped:
        raise ValueError('Unsupported feed.')
    html_page = b'<html' in stripped[:4096] or b'<!doctype html' in stripped[:4096]
    if html_page:
        parser = Links(); parser.feed(body.decode('utf-8',errors='replace')); candidates = parser.links
    else:
        if b'<!doctype' in stripped:
            raise ValueError('Unsupported XML.')
        root = ElementTree.fromstring(body)
        if root.tag == 'rss' and root.find('channel') is not None:
            candidates = [(item.findtext('link') or '',item.findtext('title') or '') for item in root.findall('./channel/item')]
        elif root.tag == '{http://www.w3.org/2005/Atom}feed':
            candidates = [(link.get('href',''),item.findtext('{*}title') or '') for item in root.findall('{*}entry')
                          for link in item.findall('{*}link') if link.get('rel','alternate') == 'alternate']
        else:
            raise ValueError('Not a regulator listing or feed.')
    found = {}
    for raw,title in candidates:
        try:
            target = official_url(urljoin(url,raw.strip()))
        except ValueError:
            continue
        title = ' '.join(title.split())[:500]
        if not raw.strip() or raw.startswith('#') or not title or target == url:
            continue
        if html_page and not re.search(r'\.pdf(?:\?|$)|notificationuser\.aspx\?id=|/circulars/[^/?]+|/document-detail\?|/web/guest/document-detail\?',target,re.I):
            continue
        key = hashlib.sha256(target.encode()).hexdigest()
        found[key] = (key,title,target)
        if len(found) >= 500:
            break
    if html_page and not found:
        raise ValueError('No recognizable publication links on this page.')
    return list(found.values())
