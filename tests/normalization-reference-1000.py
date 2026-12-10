"""Independent textual normalization audit; does not import production engine.
The reference is based on the source string and government administrative/road lists.
It does not prove that a building exists or that the business is located there.
"""
import argparse, collections, json, re, unicodedata
from pathlib import Path
from complex_reference import complex_reference
from extended_reference import extended_reference
NUM='0-9零〇一二三四五六七八九十百千兩壹貳參肆伍陸柒捌玖拾佰仟'
DIGITS='零一二三四五六七八九'
TRAN=str.maketrans('〇兩壹貳參肆伍陸柒捌玖拾佰仟','零二一二三四五六七八九十百千')
def compact(v): return re.sub(r'\s+','',unicodedata.normalize('NFKC',str(v)))
def admin_key(v): return compact(v).replace('台','臺')
def numeric(v):
    v=v.translate(TRAN)
    if v.isascii() and v.isdigit():return str(int(v))
    if all(x in DIGITS for x in v):return str(int(''.join(str(DIGITS.index(x)) for x in v)))
    if any(x.isascii() for x in v):raise ValueError('混用數字')
    total=0;pending=None;last=10000
    for x in v:
        if x in DIGITS:
            if pending not in (None,0):raise ValueError('不明中文數字')
            pending=DIGITS.index(x)
        elif x in '十百千':
            unit={'十':10,'百':100,'千':1000}[x]
            if unit>=last:raise ValueError('不明中文數字')
            total+=(1 if pending is None else pending)*unit;pending=None;last=unit
        else:raise ValueError('不明中文數字')
    return str(total+(pending or 0))

def strip_prefix(raw,admin):
    s=compact(raw);s=re.sub(r'^(?:地址|住址|通訊地址)[:：]','',s)
    z=re.match(r'^(?:\()?([0-9]{3}(?:[0-9]{2,3})?)(?:\))?(?=[\u3400-\u9fff])',s)
    code=z[1] if z else None
    if z:s=s[z.end():]
    k=admin_key(s)
    city=next((x for x in admin['districts'] if k.startswith(x)),None)
    if city is None:return None,'縣市缺漏或無法確認'
    tail=s[len(city):];district=next((d for d in sorted(admin['districts'][city],key=len,reverse=True) if admin_key(tail).startswith(d)),None)
    if district is None:return None,'行政區缺漏或無法確認'
    prefix=city+district;body=tail[len(district):]
    if code and prefix not in admin.get('postal_districts',{}).get(code[:3],[]):return None,'郵遞區號與行政區未能一致核對'
    corrections=[]
    for _ in range(5):
        t=admin_key(body)
        repeat=re.match(r'^([0-9]{3}(?:[0-9]{2,3})?)(?=[\u3400-\u9fff])',t)
        if repeat and prefix in admin.get('postal_districts',{}).get(repeat[1][:3],[]):
            following=t[repeat.end():]
            if following.startswith(prefix) or following.startswith(district) or following.startswith(city):
                body=body[repeat.end():];corrections.append('重複郵遞區號');continue
        if t.startswith(prefix):body=body[len(prefix):];corrections.append('重複縣市行政區');continue
        if t.startswith(city):
            remainder=t[len(city):]
            other=next((d for d in admin['districts'][city] if remainder.startswith(d)),None)
            if other and other!=district:return None,'重複行政區彼此矛盾'
            body=body[len(city):];corrections.append('重複縣市');continue
        if t.startswith(district):body=body[len(district):];corrections.append('重複行政區');continue
        break
    if any(admin_key(body).startswith(c) for c in admin['districts']):return None,'多個或衝突縣市'
    return (prefix,body,corrections),None

def road_reference(road,prefix,admin):
    if not road:return road,{road},'村里／鄰'
    k=admin_key(road)
    roads=admin.get('roads',{});spell=admin.get('road_spellings',{});postal=admin.get('postal_road_aliases',{})
    m=re.fullmatch(r'(.+(?:大道|路|街))([一二三四五六七八九十百千0-9]+段)',k)
    base=m[1] if m else k;suffix=m[2] if m else ''
    official=prefix in roads.get(k,[])
    baseofficial=bool(m and prefix in roads.get(base,[]))
    target=postal.get(k,{}).get(prefix) or postal.get(road,{}).get(prefix)
    if target and prefix not in roads.get(admin_key(target),[]):target=None
    expected=road
    if official:expected=spell.get(k,{}).get(prefix,k)
    elif baseofficial:expected=spell.get(base,{}).get(prefix,base)+suffix
    elif target:expected=target
    options={expected}
    if target:options.add(target)
    for a,ps in postal.items():
        if ps.get(prefix)==road and prefix in roads.get(admin_key(road),[]):options.add(a)
    if official or baseofficial:
        if road==expected:options.add(road)
    return expected,options,'官方完整路名' if official else '官方道路基名（段數依原文）' if baseofficial else '官方郵政異體字' if target else '原始地名／路名（未獨立確認）'

def build_reference(raw,admin):
    parsed,err=strip_prefix(raw,admin)
    if err:return {'reference':None,'reason':err,'evidence':'待人工查證','options':[]}
    prefix,b,corrections=parsed
    b=re.sub(r'號\(('+f'[{NUM}]+'+r'樓(?:之['+NUM+r']+)?)\)$',r'號\1',b)
    if re.search(r'[()、,，;；/。．]|(?:號.*號)|(?:地號|地段)|[及暨與](?=[0-9零一二三四五六七八九十])',b):
        return {'reference':None,'reason':'多門牌／備註／非單一門牌','evidence':'待人工拆分','options':[],'redundancy':corrections}
    pat=rf'(?P<place>.*?)(?P<door>[{NUM}]+)(?:(?:之|[-–－])(?P<sub>[{NUM}]+))?號(?:(?:之|[-–－])(?P<post>[{NUM}]+))?(?P<floor>.*)'
    m=re.fullmatch(pat,b)
    if not m:return {'reference':None,'reason':'門牌缺漏／非標準門牌／無法確定單一門牌','evidence':'待人工查證','options':[],'redundancy':corrections}
    if m['sub'] and m['post']:return {'reference':None,'reason':'雙重附號需核對','evidence':'待人工查證','options':[]}
    try:
        door=numeric(m['door']);sub=m['sub'] or m['post'];door+=('之'+numeric(sub) if sub else '')+'號'
        floor=m['floor'];floor_norm=''
        if floor:
            f=re.fullmatch(rf'([{NUM}]+)(?:樓|[fF])(?:(?:之|[-–－])([{NUM}]+))?',floor)
            underground=re.fullmatch(rf'(?:地下([{NUM}]+)(?:樓|層)|[bB]([{NUM}]+)(?:樓|[fF])?)(?:(?:之|[-–－])([{NUM}]+))?',floor)
            if f:floor_norm=numeric(f[1])+'樓'+('之'+numeric(f[2]) if f[2] else '')
            elif underground:floor_norm='地下'+numeric(underground[1] or underground[2])+'樓'+('之'+numeric(underground[3]) if underground[3] else '')
            elif floor=='地下室':floor_norm=floor
            else:return {'reference':None,'reason':'門牌後含不明樓層或其他文字','evidence':'待人工拆分','options':[],'redundancy':corrections}
        place=m['place'];village='';neighbor='';lane=''
        for v in sorted((v for v,ps in admin['villages'].items() if prefix in ps),key=len,reverse=True):
            if admin_key(place).startswith(v):village=v;place=place[len(v):];break
        n=re.match(rf'([{NUM}]+)鄰',place)
        if n:neighbor=numeric(n[1])+'鄰';place=place[n.end():]
        for u in ('衖','弄','巷'):
            t=re.search(rf'([{NUM}]+){u}$',place)
            if t:lane=numeric(t[1])+u+lane;place=place[:t.start()]
        t=re.fullmatch(rf'(.+(?:大道|路|街))([{NUM}]+)段',place)
        if t:
            section=int(numeric(t[2]));place=t[1]+(DIGITS[section] if 0<section<10 else str(section))+'段'
        if not (place or village) or re.fullmatch(r'[一二三四五六七八九十百千0-9]+段',place):return {'reference':None,'reason':'缺地名或道路名','evidence':'待人工查證','options':[]}
        if place and not re.fullmatch(r'[\u3400-\u9fff\U00020000-\U0002fa1f0-9]+',place):return {'reference':None,'reason':'地名含非一般地址字元','evidence':'待人工查證','options':[]}
        road,variants,evidence=road_reference(place,prefix,admin)
        result=prefix+village+neighbor+road+lane+door+floor_norm
        options=sorted({prefix+village+neighbor+x+lane+door+floor_norm for x in variants})
        return {'reference':result,'reason':'；'.join(corrections) or '單一地址可按明確格式核對','evidence':evidence,'options':options}
    except (ValueError,TypeError,OverflowError):return {'reference':None,'reason':'數字或樓層語意無法確定','evidence':'待人工查證','options':[]}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--admin',required=True);ap.add_argument('--rerun',required=True);ap.add_argument('--out',required=True);a=ap.parse_args()
    admin=json.loads(Path(a.admin).read_text());data=json.loads(Path(a.rerun).read_text());records=data['records'];out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    assert len(records)==1000
    refs=[]
    for r in records:
        ref=build_reference(r['raw'],admin)
        baseline=ref['reference'] is not None
        if not baseline:
            additional=complex_reference(r['raw'],admin)
            evidence='獨立複合地址文法及官方路名／村里'
            if additional is None:
                additional=extended_reference(r['raw'],admin,Path(a.admin).parent)
                evidence='獨立門牌索引或明確棟別／跨道路結構'
            if additional is not None:
                ref={**ref,'reference':additional,'options':[additional],'reason':'複合地址獨立結構與官方路名核對','evidence':evidence}
        refs.append({'id':r['id'],'raw':r['raw'],**ref,'baseline_judged':baseline})
    (out/'reference.json').write_text(json.dumps(refs,ensure_ascii=False,indent=2))
    report=[]
    for ref,r in zip(refs,records):
        assert ref['id']==r['id'] and ref['raw']==r['raw']
        expected=ref['reference'];actual=r['output'];options=ref['options']
        if expected is None:
            status='待人工複核';reason=ref['reason']
        elif actual in options:
            status='原本正確' if ref['raw'] in options else '正規化正確';reason=ref['reason']
        else:
            status='正規化不符'
            if '重複' in ref['reason']:reason='重複縣市／行政區／郵遞區號'
            elif re.search(r'號\s*[（(].*樓[）)]$',ref['raw']):reason='括號樓層未統一'
            elif re.search(r'號(?:之|-)[0-9]+$',ref['raw']):reason='附號順序未統一'
            elif re.search(r'[零〇一二三四五六七八九十百千]+之[零〇一二三四五六七八九十百千]+號',ref['raw']):reason='中文附號數字未統一'
            else:reason='輸出與獨立文字標準不符'
        report.append({**ref,'actual':actual,'engine_status':r['status'],'candidates':r['candidates'],'classification':status,'finding':reason,'matches_browser':r['matchesBrowser']})
    counts=collections.Counter(r['classification'] for r in report)
    evidence=collections.Counter(r['evidence'] for r in report)
    judged=sum(counts[k] for k in ('原本正確','正規化正確','正規化不符'))
    summary={'total':len(report),'classification':dict(counts),'judged':judged,'baseline_judged':sum(r['baseline_judged'] for r in report),'complex_judged':sum(not r['baseline_judged'] and r['reference'] is not None for r in report),'correct_among_judged':(counts['原本正確']+counts['正規化正確'])/judged if judged else None,'dirty_success_rate':counts['正規化正確']/(counts['正規化正確']+counts['正規化不符']) if counts['正規化正確']+counts['正規化不符'] else None,'evidence':dict(evidence),'pending_reasons':dict(collections.Counter(r['finding'] for r in report if r['classification']=='待人工複核')),'failure_reasons':dict(collections.Counter(r['finding'] for r in report if r['classification']=='正規化不符')),'rerun_matches_browser':sum(r['matches_browser'] for r in report),'revision':data['revision'],'scope':'文字格式與輸入語意，非全地址真實存在或位置驗證'}
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));(out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print('TEXT_NORMALIZATION_AUDIT '+json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main()
