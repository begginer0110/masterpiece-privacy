"""Local validation: python3 scripts/check_catalog.py [previous-git-revision]."""
from pathlib import Path
import json
import hashlib
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MUSEUM = ROOT / 'emuseum'
PLACEHOLDER = '8e983c6a3d49f1ef5f118757e754005ff64733324d3d2d96ace9646d6b6037d8'


def check_items(items):
    ids = [a['id'] for a in items]
    assert all(ids) and len(ids) == len(set(ids)), 'Missing or duplicate ID'
    return {a['id']: a for a in items}


def check_bundles(previous):
    bundles = check_items(json.loads((ROOT / 'bundles.json').read_text()))
    assert previous.keys() <= bundles.keys(), 'Existing bundles removed'
    files = set()
    for key, bundle in bundles.items():
        assert re.fullmatch(r'com\.masterpiece\.bundle\.[a-zA-Z0-9_-]+', key), 'Free catalog only'
        assert type(bundle['version']) is int and bundle['version'] >= 1, key
        assert bundle['category'] in ['작가별', '사조·시대별', '주제별', '주제·테마', '미술관별', '계절·날씨'], key
        items = check_items(bundle['artworks'])
        names = {a['wikimediaFile'] for a in items.values()}
        assert len(names) == bundle['artworkCount'] == len(items) > 0, key
        assert bundle['previewFileNames'] and set(bundle['previewFileNames']) <= names, key
        assert all(n and Path(n).name == n and not n.startswith('.') for n in names), key
        files.update(names)
        if key in previous:
            old = previous[key]
            changed = [(a['id'], a['wikimediaFile']) for a in old['artworks']] != [(a['id'], a['wikimediaFile']) for a in items.values()]
            assert bundle['version'] >= old['version'] + int(changed), key + ' needs a version bump'
    rights = json.loads((ROOT / 'commons-rights.json').read_text())
    for name in files:
        assert name in rights, name + ' missing Commons record'
        record = rights[name]
        assert record['pageID'] and record['license'] and record['retrieved'], name
        assert record['source'].startswith('https://commons.wikimedia.org/wiki/'), name
        if record['license'].startswith('CC BY'):
            assert record['creator'] and record['licenseURL'], name
    print(len(bundles), 'bundles,', len(files), 'distinct Wikimedia files')


def widget_rows(items):
    photos = {}
    for row in items:
        data = (MUSEUM / 'images' / (row['id'] + '.webp')).read_bytes()
        key = hashlib.sha256(data).digest()
        row['photoID'] = photos.setdefault(key, row['id'])
        if row['photoID'] == row['id']:
            row.pop('photoID')
    fields = ('id', 'title', 'artist', 'image', 'era', 'medium', 'photoID')
    return [{k: x[k] for k in fields if x.get(k) or k == 'artist'} for x in items]


def check_museum():
    items = json.loads((MUSEUM / 'emuseum.json').read_text())
    widget = json.loads((MUSEUM / 'emuseum_widget.json').read_text())
    ids = check_items(items)
    assert not set(ids).intersection(check_items(json.loads((MUSEUM / 'pending-images.json').read_text())))
    expected = [dict(item) for item in items]
    assert widget == widget_rows(expected) and expected == items, 'Refresh photo IDs and widget metadata'
    for x in items:
        file = x['id'] + '.webp'
        assert x['image'].endswith('/images/' + file) and x['glsv'] == '1' and x['pageURL'], file
        data = (MUSEUM / 'images' / file).read_bytes()
        assert data[8:12] == b'WEBP' and hashlib.sha256(data).hexdigest() != PLACEHOLDER, file
    print(len(items), 'matching museum records')


if __name__ == '__main__':
    if sys.argv[1:] == ['--rebuild-widget']:
        source = MUSEUM / 'emuseum.json'
        rows = json.loads(source.read_text())
        check_items(rows)
        widget = widget_rows(rows)
        source.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n')
        (MUSEUM / 'emuseum_widget.json').write_text(json.dumps(widget, ensure_ascii=False) + '\n')
        sys.argv.pop()
    old = {}
    if len(sys.argv) > 1:
        old = check_items(json.loads(subprocess.check_output(['git', 'show', sys.argv[1] + ':bundles.json'], cwd=ROOT)))
    check_bundles(old)
    check_museum()
