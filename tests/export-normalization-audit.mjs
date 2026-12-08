import {readFileSync,writeFileSync} from 'node:fs';
import * as X from '../_audit_site/vendor/xlsx.mjs';
const dir='test-evidence-text/',s=JSON.parse(readFileSync(dir+'summary.json')),r=JSON.parse(readFileSync(dir+'report.json'));
const wb=X.utils.book_new();
function add(name,data,widths){const ws=X.utils.aoa_to_sheet(data);ws['!cols']=widths.map(wch=>({wch}));ws['!autofilter']={ref:ws['!ref']};X.utils.book_append_sheet(wb,ws,name)}
const c=s.classification;
add('驗收摘要',[['指標','筆數或比率','說明'],['樣本數',s.total,'原始Excel固定，不依輸出選擇案例'],...Object.entries(c).map(([k,v])=>[k,v,'']),['可判定',s.judged,''],['可判定案例通過率',s.correct_among_judged,'不代表全部1000筆的真實地址正確率'],['須修正案例成功率',s.dirty_success_rate,''],['與先前網站輸出一致',s.rerun_matches_browser,''],...Object.entries(s.failure_reasons),...Object.entries(s.pending_reasons),['資料版本',s.revision,'僅文字格式；不驗證門牌存在及座標'],['資料來源','https://data.gov.tw/dataset/8938','政府道路：https://data.gov.tw/dataset/35321；行政區：https://data.gov.tw/dataset/102011']], [38,45,75]);
for(const [name,rows] of [['全部1000筆',r],['格式不符',r.filter(x=>x.classification==='正規化不符')],['待複核',r.filter(x=>x.classification==='待人工複核')]]){
add(name,[['ID','原始地址','獨立文字參考','引擎輸出','判定','原因','佐證','候選文字','允許等價文字','來源'],...rows.map(x=>[x.id,x.raw,x.reference,x.actual,x.classification,x.finding,x.evidence,x.candidates.join('；'),x.options.join('；'),'https://data.gov.tw/dataset/8938'])],[9,50,50,50,19,34,34,50,50,42])}
writeFileSync(dir+'real-address-1000-normalization-audit.xlsx',Buffer.from(X.write(wb,{type:'array',bookType:'xlsx'})));
