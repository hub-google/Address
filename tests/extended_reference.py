"""Independent reference for additional explicit text forms and missing 號.
Only input and source indexes are used; never the production engine output.
"""
import gzip
import json
import re
from functools import lru_cache
from pathlib import Path
from complex_reference import compact, key, num, door, floor, location, complex_reference, N, D, CN


def split_admin(raw, admin):
    s = compact(raw)
    city = next((c for c in admin['districts'] if key(s).startswith(c)), None)
    if not city:
        return None
    tail = s[len(city):]
    district = next((d for d in sorted(admin['districts'][city], key=len, reverse=True) if key(tail).startswith(d)), None)
    if not district:
        return None
    prefix = city + district
    body = tail[len(district):]
    for _ in range(8):
        if key(body).startswith(prefix):
            body = body[len(prefix):]
            continue
        z = re.match(r'([0-9]{3}(?:[0-9]{2,3})?)', body)
        if z and prefix in admin.get('postal_districts', {}).get(z[1][:3], []) and key(body[z.end():]).startswith(prefix):
            body = body[z.end():]
            continue
        break
    if any(key(body).startswith(c) for c in admin['districts']):
        return None
    if any(key(body).startswith(d) for d in admin['districts'][city] if d != district):
        return None
    return prefix, body


def bucket(body):
    value = 2166136261
    for byte in body.encode('utf-8'):
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return f'{value & 4095:03x}'


@lru_cache(maxsize=24)
def indexed_rows(data_dir, body):
    root = Path(data_dir)
    manifest = json.loads((root / 'manifest.json').read_text())
    path = root / manifest['revision'] / (bucket(body) + '.json.gz')
    if not path.is_file():
        return []
    with gzip.open(path, 'rt') as stream:
        return [r for r in json.load(stream) if r[0] == body]


def missing_door(prefix, body, admin, data_dir):
    # A missing marker is different from a missing house number. Require an
    # explicit number, a complete administrative prefix, and an indexed row.
    if not data_dir or re.search(r'號|地號|地段|信箱|[、,;；/()\[\]]', body):
        return None
    m = re.fullmatch(rf'(?P<place>[\u3400-\u9fff0-9]+?)(?P<door>{D})', body)
    if not m or not re.search(r'[\u3400-\u9fff]$', m['place']):
        return None
    place = m['place']
    def unit(match):
        value = int(num(match[1]))
        return (CN[value] if match[2] == '段' and 0 < value < 10 else str(value)) + match[2]
    place = re.sub(rf'({N})(段|巷|弄|衖|鄰)', unit, place)
    suffix = door(m['door']) + '號'
    body_key = key(place + suffix)
    # Retain an explicitly supplied, independently verified village. An alias
    # may remove that village only for lookup, never from the output address.
    variants = {body_key}
    village = next((v for v in sorted(admin.get('villages', {}), key=len, reverse=True) if prefix in admin['villages'][v] and body_key.startswith(v)), None)
    if village:
        stripped = re.sub(r'^\d+鄰', '', body_key[len(village):])
        if re.search(r'[\u3400-\u9fff]', stripped):
            variants.add(stripped)
    hits = set()
    for variant in variants:
        for row in indexed_rows(str(data_dir), variant):
            if len(row) < 4 or not row[1].startswith(prefix):
                continue
            actual = key(row[1][len(prefix):])
            if actual not in variants:
                continue
            hits.add(tuple(row[1:4]))
    if len(hits) != 1:
        return None
    return prefix + place + suffix


def extended_reference(raw, admin, data_dir=None):
    try:
        parsed = split_admin(raw, admin)
        if not parsed:
            return None
        prefix, body = parsed
        if '號' not in body:
            return missing_door(prefix, body, admin, data_dir)
        if re.search(r'地號|地段|信箱', body):
            return None
        # Two or more explicit roads: each entire component must pass the
        # independent existing grammar, and each must name its own road.
        pieces = re.split(r'[、及](?=[\u3400-\u9fff]+(?:路|街|大道))', body)
        if len(pieces) > 1 and all(re.match(r'[\u3400-\u9fff]+(?:路|街|大道)', piece) for piece in pieces):
            results = [complex_reference(prefix + piece, admin) for piece in pieces]
            if all(results):
                return prefix + '、'.join(r[len(prefix):] for r in results)
        # An explicit building/unit label is not a new doorplate. Only accept
        # recognisable label grammar; preserve its complete text and do not
        # invent or assert an actual business, room, or floor number.
        m = re.fullmatch(rf'(?P<place>.*?)(?P<door>{D})號(?P<suffix>[^號]+)', body)
        if not m:
            return None
        road = location(m['place'], prefix, admin)
        if road is None:
            return None
        suffix = m['suffix']
        if re.fullmatch(r'[A-Za-z0-9]+棟', suffix):
            return prefix + road + door(m['door']) + '號' + suffix
        f = re.fullmatch(rf'({N})(?:樓|[fF])((?:[A-Za-z0-9-]+櫃|[\u3400-\u9fff]{{1,30}}(?:室|展|部份|部分|全部|櫃位|櫃)))', suffix)
        if f and not re.search(r'地號|地段|信箱|[樓層號]', f[2]):
            return prefix + road + door(m['door']) + '號' + num(f[1]) + '樓' + f[2]
        return None
    except (ValueError, KeyError, TypeError, OverflowError):
        return None


if __name__ == '__main__':
    p = '測試市甲區'
    admin = {'districts': {'測試市': ['甲區', '乙區']}, 'roads': {'試驗路': [p], '研究街': [p]}, 'villages': {}}
    good = {'試驗路13號及研究街17號': '試驗路13號、研究街17號', '試驗路13號B棟': '試驗路13號B棟', '試驗路17號四樓實驗室': '試驗路17號4樓實驗室', '試驗路19號2樓A-01櫃': '試驗路19號2樓A-01櫃'}
    for raw, expected in good.items():
        assert extended_reference(p + raw, admin) == p + expected, raw
    for raw in ['試驗路13號及不存在街17號', '試驗路13', '試驗路13號3樓4樓室', '試驗路13號2樓999', '乙區試驗路13號B棟']:
        assert extended_reference(p + raw, admin) is None, raw
    print('EXTENDED_REFERENCE_VERIFIED', len(good), 5)
