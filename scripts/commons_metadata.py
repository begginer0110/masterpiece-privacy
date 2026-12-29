"""Refresh source evidence for review. No image downloads or publishing."""
import datetime
import html
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import urlencode, quote

ROOT = Path(__file__).resolve().parents[1]


def metadata(files):
    params = dict(action='query', format='json', prop='imageinfo', iiprop='extmetadata',
                  redirects=1, iiextmetadatafilter='LicenseShortName|LicenseUrl|Artist|AttributionRequired|Restrictions',
                  titles='|'.join('File:' + name for name in files))
    raw = subprocess.check_output([
        'curl', '--max-time', '40', '--retry', '2', '-fsS',
        '-A', 'MasterpieceWidget/1.9 (catalog verification; https://begginer0110.github.io/masterpiece-privacy/privacy-policy.html)',
        'https://commons.wikimedia.org/w/api.php?' + urlencode(params)])
    query = json.loads(raw)['query']
    aliases = {item['from']: item['to'] for key in ('normalized', 'redirects') for item in query.get(key, [])}
    pages = {p['title']: p for p in query['pages'].values()}
    for file in files:
        title = 'File:' + file
        for _ in range(5):
            title = aliases.get(title, title)
        page = pages.get(title, {})
        data = page.get('imageinfo', [{}])[0].get('extmetadata', {})

        def field(key):
            plain = html.unescape(re.sub('<[^>]+>', ' ', data.get(key, {}).get('value', '')))
            return ' '.join(plain.split()) or None

        yield file, dict(source='https://commons.wikimedia.org/wiki/' + quote(title.replace(' ', '_')),
                         pageID=page.get('pageid'), creator=field('Artist'),
                         license=field('LicenseShortName'), licenseURL=field('LicenseUrl'),
                         attributionRequired=field('AttributionRequired'), restrictions=field('Restrictions'),
                         retrieved=datetime.date.today().isoformat())


if __name__ == '__main__':
    bundles = json.loads((ROOT / 'bundles.json').read_text())
    files = sorted({a['wikimediaFile'] for b in bundles for a in b['artworks']})
    result = {}
    for i in range(0, len(files), 20):
        result.update(metadata(files[i:i+20]))
        time.sleep(1)
    (ROOT / 'commons-rights.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print('Checked', len(result), 'files. Missing license:', [k for k, v in result.items() if not v['license']])
