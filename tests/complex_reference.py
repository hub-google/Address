"""Independent text-only oracle for explicit complex addresses.
Never consume the engine output; unresolved inputs remain unresolved.
"""
import re
import unicodedata

N = r'[0-9零〇○一二三四五六七八九十百千兩壹貳參肆伍陸柒捌玖拾佰仟]+'
D = N + r'(?:[之\-–—]' + N + r')?'
CN = '零一二三四五六七八九'

def compact(s):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', s))

def key(s):
    return s.replace('台', '臺')

def num(s):
    s = s.translate(str.maketrans('〇○兩壹貳參肆伍陸柒捌玖拾佰仟', '零零二一二三四五六七八九十百千'))
    if all(c in CN or c in '0123456789' for c in s):
        v = int(''.join(str(CN.index(c)) if c in CN else c for c in s))
    else:
        if any(c in '0123456789' for c in s): raise ValueError('mixed units')
        v = 0; digit = None; last = 10000
        for c in s:
            if c in CN:
                if digit not in (None, 0): raise ValueError('ambiguous numeral')
                digit = CN.index(c)
            else:
                unit = {'十':10,'百':100,'千':1000}[c]
                if unit >= last: raise ValueError('unit order')
                v += (1 if digit is None else digit)*unit; digit = None; last = unit
        v += digit or 0
    if v <= 0: raise ValueError('nonpositive')
    return str(v)

def door(s):
    return '之'.join(num(x) for x in re.split(r'[之\-–—]', s))

def floor(s):
    if not s: return ''
    if s == '地下室': return s
    m = re.fullmatch(rf'({N})(?:樓|[fF])(?:[之-]({N}))?', s)
    if m: return num(m[1])+'樓'+('之'+num(m[2]) if m[2] else '')
    m = re.fullmatch(rf'(?:地下({N})(?:樓|層)|[bB]({N})(?:樓|[fF])?)', s)
    if m: return '地下'+num(m[1] or m[2])+'樓'
    m = re.fullmatch(rf'({N})(?:樓|[fF])?[~～至-]({N})(?:樓|[fF])', s)
    if m and int(num(m[1])) < int(num(m[2])): return num(m[1])+'樓至'+num(m[2])+'樓'
    m = re.fullmatch(rf'({N})樓之({N})((?:[、,]之{N})+)', s)
    if m: return '、'.join(num(m[1])+'樓之'+num(x) for x in [m[2],*re.findall(N,m[3])])
    if re.fullmatch(rf'(?:{N}樓){{2,}}', s): return '、'.join(num(x)+'樓' for x in re.findall(N,s))
    if re.fullmatch(rf'、?{N}(?:樓|[fF])?(?:[、,及與暨]{N}(?:樓|[fF])?)*[、,及與暨]{N}(?:樓|[fF])', s):
        return '、'.join(num(re.sub(r'[樓fF]$', '', x))+'樓' for x in re.split(r'[、,及與暨]',s.lstrip('、')))
    return None

def location(place,prefix,admin):
    # Match a whole official road, or a verified village with a direct door.
    villages=admin.get('villages',{}); roads=admin.get('roads',{}); spell=admin.get('road_spellings',{})
    candidates=['']+sorted((v for v,p in villages.items() if prefix in p and key(place).startswith(v)),key=len,reverse=True)
    out=set()
    for village in candidates:
        tail=place[len(village):]; lead=village
        m=re.match(rf'({N})鄰',tail)
        if m:
            if not village: continue
            lead+=num(m[1])+'鄰'; tail=tail[m.end():]
        lane=''
        for unit in ('衖','弄','巷'):
            m=re.search(rf'({N}){unit}$',tail)
            if m: lane=num(m[1])+unit+lane;tail=tail[:m.start()]
        if not tail:
            if village: out.add(lead+lane)
            continue
        m=re.fullmatch(rf'(.+(?:路|街|大道))({N})段',tail)
        section=''; root=tail
        if m:
            v=int(num(m[2])); section=(CN[v] if v<10 else str(v))+'段';root=m[1]
        full=key(root+section); base=key(root)
        if prefix in roads.get(full,[]):
            out.add(lead+spell.get(full,{}).get(prefix,full)+lane)
        elif section and prefix in roads.get(base,[]) and prefix in admin.get('doorplate_roads',{}).get(full,[]):
            out.add(lead+spell.get(base,{}).get(prefix,base)+section+lane)
        else:
            alias=admin.get('postal_road_aliases',{}).get(full,{}).get(prefix)
            if alias and prefix in roads.get(alias,[]): out.add(lead+spell.get(alias,{}).get(prefix,alias)+lane)
    return next(iter(out)) if len(out)==1 else None

def complex_reference(raw,admin):
    """Return canonical text only for independently verifiable explicit syntax."""
    try:
        s=compact(raw); s=re.sub(r'^(?:地址|住址|通訊地址)[:：]','',s)
        city=next((c for c in admin['districts'] if key(s).startswith(c)),None)
        if not city: return None
        tail=s[len(city):]; district=next((d for d in sorted(admin['districts'][city],key=len,reverse=True) if key(tail).startswith(d)),None)
        if not district: return None
        prefix=city+district; body=tail[len(district):]
        # Only remove exact repeated administration or a verified postal prefix.
        for _ in range(8):
            if key(body).startswith(prefix): body=body[len(prefix):];continue
            m=re.match(r'([0-9]{3}(?:[0-9]{2,3})?)',body)
            if m and prefix in admin.get('postal_districts',{}).get(m[1][:3],[]) and key(body[m.end():]).startswith(prefix): body=body[m.end():];continue
            break
        if any(key(body).startswith(c) for c in admin['districts']): return None
        if any(key(body).startswith(d) for d in admin['districts'][city] if d!=district): return None
        if re.search(r'地號|地段|信箱',body): return None
        notes=''
        while True:
            m=re.search(r'(\([^()\[\]]+\)|\[[^()\[\]]+\])$',body)
            if not m: break
            # Explicit bracketed floor expressions are structural, not notes.
            inner=m[0][1:-1]
            if m[0].startswith('(') and floor(inner) is not None: break
            if re.search(r'\d+號|地號|地段',inner): return None
            notes=m[0]+notes;body=body[:m.start()]
        # Explicit shared-road list. Keep the floor scope as written, rather
        # than silently applying the trailing floor to every building.
        m=re.fullmatch(rf'(?P<place>.*?)(?P<doors>{D}(?:[、,]{D})*)號(?P<suffix>.*)',body)
        if not m or not m['place']: return None
        road=location(m['place'],prefix,admin)
        if road is None: return None
        terms=m['doors'].split('、') if '、' in m['doors'] else m['doors'].split(',')
        if len(terms)>1:
            affixed=['之' in door(x) for x in terms]
            if any(affixed) and not all(affixed):
                if affixed[0] or not all(door(x).startswith(door(terms[0])+'之') for x in terms[1:]): return None
        suffix=m['suffix']; ds='、'.join(door(x) for x in terms)+'號'
        # Separate repeated explicit door tokens on the same verified road.
        # Require each separator or adjacent explicit marker to be unambiguous.
        if '號' in suffix:
            if len(terms)!=1: return None
            pieces=[]; rest=suffix
            while '號' in rest:
                mm=re.fullmatch(rf'(.*?)(?:[、,及.]|(?<=^))({D})號(.*)',rest)
                if not mm: return None
                f=floor(mm[1]);
                if f is None: return None
                pieces.append(f+'、'+door(mm[2])+'號');rest=mm[3]
            suffix=rest;ds+=''.join(pieces)
        if re.fullmatch(r'\([^()]+\)',suffix): suffix=suffix[1:-1]
        f=floor(suffix)
        if f is None:
            # Only recognize an explicit floor token followed by a labelled
            # commercial suffix. Never reinterpret unknown trailing digits.
            mm=re.fullmatch(rf'([bB]{N}(?:[fF樓])?|{N}[fF])(-[A-Za-z\u3400-\u9fff].*|[\u3400-\u9fff][^號]*)',suffix)
            if not mm: return None
            f=floor(mm[1]);
            if f is None or re.match(r'[樓層0-9fF]',mm[2]): return None
            f+=mm[2]
        # New audit is for structured cases or explicit mixed numerals only;
        # ordinary single doors stay with the original independent reference.
        return prefix+road+ds+f+notes
    except (ValueError,KeyError,TypeError,OverflowError):
        return None

if __name__ == '__main__':
    p='測試市甲區'; admin={'districts':{'測試市':['甲區','乙區']},'roads':{'試驗路':[p]},'villages':{}}
    positive={
        '試驗路13號2、4樓(辦公處)':'試驗路13號2樓、4樓(辦公處)',
        '試驗路21、23號':'試驗路21、23號',
        '試驗路21號2至4樓、23號5樓':'試驗路21號2樓至4樓、23號5樓',
        '試驗路31號B2F-櫃位':'試驗路31號地下2樓-櫃位',
        '試驗路37號3樓之2、之4':'試驗路37號3樓之2、3樓之4',
        '試驗路43號(一樓展區)':'試驗路43號(一樓展區)',
        '試驗路五０之一號':'試驗路50之1號',
    }
    for raw,expected in positive.items():
        assert complex_reference(p+raw,admin)==p+expected,raw
    for raw in ['試驗路','試驗路7之1、2號','試驗路7號B2-3','不存在路9號','乙區試驗路9號','試驗路9號(12號)']:
        assert complex_reference(p+raw,admin) is None,raw
    print('COMPLEX_REFERENCE_INDEPENDENT_VERIFIED',len(positive),6)
