"""保存公开前端与接口线索。运行 python backend/inspect_reference.py。"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'evidence'
OUT.mkdir(parents=True, exist_ok=True)
URL = 'https://dog.etftrack.cc.cd/'


def fetch(url):
    request = Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'text/html,application/javascript,application/json', 'Referer': URL})
    with urlopen(request, timeout=20) as response:
        data = response.read(8_000_001)
        if len(data) > 8_000_000:
            raise ValueError('响应超过8MB，停止读取')
        return data.decode('utf-8', errors='replace')


def main():
    report = {'checked_at': datetime.now(timezone.utc).isoformat(), 'page': URL, 'files': [], 'candidates': [], 'errors': []}
    try:
        html = fetch(URL)
        (OUT / 'reference.html').write_text(html, encoding='utf-8')
        report['files'].append('reference.html')
        scripts = re.findall(r'<script[^>]+src=[\"\x27]([^\"\x27]+)', html)
        texts = [html]
        for index, src in enumerate(dict.fromkeys(scripts)):
            url = urljoin(URL, src)
            if urlparse(url).netloc != urlparse(URL).netloc:
                continue
            try:
                content = fetch(url)
                filename = f'script-{index:02d}.js'
                (OUT / filename).write_text(content, encoding='utf-8')
                report['files'].append(filename)
                texts.append(content)
            except (HTTPError, URLError, TimeoutError, ValueError) as error:
                report['errors'].append({'url': url, 'error': str(error)})
        candidates = set()
        for content in texts:
            for item in re.findall(r'[\"\x27`]([^\"\x27`\s]*(?:/api/|https://)[^\"\x27`\s]*)[\"\x27`]', content):
                candidates.add(item)
        report['candidates'] = sorted(candidates)
    except (HTTPError, URLError, TimeoutError, ValueError) as error:
        report['errors'].append({'url': URL, 'error': str(error)})
    (OUT / 'inspection.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
