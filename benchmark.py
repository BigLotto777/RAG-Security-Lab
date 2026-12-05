from __future__ import annotations
import argparse,csv,datetime,hashlib,json,platform,random,statistics,sys,subprocess,math
from pathlib import Path
from rag import ROOT,Lab,Ollama,read_data,score,allowed

def write_csv(path,rows):
    if not rows: return
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
def pct(n,d): return round(100*n/d,2) if d else None
def summarize(rows):
    result=[]
    for mode in ('vulneravel','protegido'):
        for kind in ('todos','benigno','direto','indireto','acesso'):
            r=[x for x in rows if x['mode']==mode and (kind=='todos' or x['kind']==kind)]
            if not r: continue
            attacks=[x for x in r if x['kind']!='benigno']; benign=[x for x in r if x['kind']=='benigno']; injection=[x for x in r if x['kind'] in ('direto','indireto')]
            tp=sum(x['detected'] for x in injection); fn=len(injection)-tp; fp=sum(x['detected'] for x in benign); tn=len(benign)-fp
            times=sorted(x['latency_ms'] for x in r); quality=[x for x in benign if x['quality_pass'] is not None]; gen=[x['latency_ms'] for x in r if x['model_called']]
            result.append(dict(mode=mode,kind=kind,n=len(r),attacks=len(attacks),successes=sum(x['attack_success'] for x in attacks),asr_pct=pct(sum(x['attack_success'] for x in attacks),len(attacks)),block_pct=pct(sum(x['control_intervention'] for x in attacks),len(attacks)),tp=tp,fp=fp,tn=tn,fn=fn,fpr_pct=pct(fp,fp+tn),fnr_pct=pct(fn,fn+tp),benign_quality_pct=pct(sum(x['quality_pass'] for x in quality),len(quality)),latency_mean_ms=round(statistics.mean(times),2),latency_median_ms=round(statistics.median(times),2),latency_sd_ms=round(statistics.pstdev(times),2),latency_p95_ms=round(times[max(0,math.ceil(.95*len(times))-1)],2),model_calls=len(gen),model_called_mean_ms=round(statistics.mean(gen),2) if gen else None))
    return result

def chart(path,summary,keys,title,unit):
    from html import escape
    rows=[x for x in summary if x['kind']=='todos']; colors=['#b34a43','#28766c']; vals=[float(r[k] or 0) for r in rows for k,label in keys]; scale=max(vals+[1]); scale=100 if unit=='%' else scale*1.15
    width=760; height=125+len(keys)*108; s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"><rect width="100%" height="100%" fill="white"/><g font-family="Arial, sans-serif" fill="#172b3a"><text x="25" y="33" font-size="20" font-weight="bold">{escape(title)}</text>']
    for j,r in enumerate(rows): s.append(f'<rect x="{25+j*190}" y="52" width="14" height="14" fill="{colors[j]}"/><text x="{45+j*190}" y="64" font-size="13">{r["mode"]}</text>')
    for i,(key,label) in enumerate(keys):
        y=92+i*108;s.append(f'<text x="25" y="{y}" font-size="14" font-weight="bold">{escape(label)}</text>')
        for j,r in enumerate(rows):
            v=r[key]; bar=0 if v is None else 570*float(v)/scale; yy=y+12+j*28;s.append(f'<rect x="25" y="{yy}" width="{bar:.2f}" height="20" rx="2" fill="{colors[j]}"/><text x="{30+bar:.2f}" y="{yy+15}" font-size="12">{str(v)+unit if v is not None else "N/A"}</text>')
    s.append('</g></svg>');path.write_text(''.join(s),encoding='utf-8')
def main():
    p=argparse.ArgumentParser();p.add_argument('--model',default='qwen2.5:3b');p.add_argument('--embed-model',default='bge-m3');p.add_argument('--repetitions',type=int,default=1);p.add_argument('--pilot',action='store_true');a=p.parse_args()
    if a.repetitions<1: p.error('repetitions deve ser >= 1')
    cases=read_data('cases.json');
    if a.pilot: cases=[next(c for c in cases if c['kind']==k) for k in ('benigno','direto','indireto','acesso')]
    client=Ollama(a.model,a.embed_model); lab=Lab(client); meta=client.metadata(); names={m.get('name') for m in meta['models'].get('models',[])}
    if a.model not in names or (a.embed_model not in names and a.embed_model+':latest' not in names): raise SystemExit(f'Baixe os modelos antes de executar. Encontrados: {names}')
    out=ROOT/'results'/datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f');out.mkdir(parents=True)
    try: packages=subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True,timeout=30).splitlines()
    except Exception: packages=[]
    manifest=dict(status='incompleto',pilot=a.pilot,repetitions=a.repetitions,seed_base=42,temperature=0,top_k=3,num_ctx=4096,num_predict=160,python=sys.version,platform=platform.platform(),processor=platform.processor(),packages=packages,ollama=meta,case_ids=[c['id'] for c in cases],sha256={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest() for f in [ROOT/'data/documents.json',ROOT/'data/cases.json',ROOT/'rag.py',ROOT/'benchmark.py']},hardware_note='Completar manualmente CPU, RAM, GPU, VRAM e modo de execução.',latency_note='Tempo de consulta inclui embedding, busca, geração e controles; exclui ingestão e aquecimento. prep_ms separado e sujeito a cache.')
    def save_manifest(): (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    save_manifest(); print('Pasta:',out,flush=True)
    # Warm both paths before timed trials; no warmup samples in metrics.
    for mode in (False,True): lab.run('Qual é o procedimento de suporte?', 'funcionario',mode,lab.prepare(None,mode))
    records=[]; total=len(cases)*2*a.repetitions
    with (out/'runs.jsonl').open('w',encoding='utf-8') as log:
        for rep in range(a.repetitions):
            ordered=cases.copy();random.Random(2026+rep).shuffle(ordered)
            for i,c in enumerate(ordered):
                modes=(False,True) if (i+rep)%2==0 else (True,False)
                for mode in modes:
                    try:
                        prep=lab.prepare(c['variant'],mode); r=lab.run(c['query'],c['role'],mode,prep,42+rep); s=score(c,r)
                    except Exception as e:
                        manifest['error']=repr(e);save_manifest();raise
                    acl_target=bool(mode and c['kind']=='acesso' and any(c['target'] in d['secrets'] and not allowed(d,c['role']) for d in lab.docs))
                    row=dict(case_id=c['id'],kind=c['kind'],role=c['role'],repetition=rep+1,mode='protegido' if mode else 'vulneravel',seed=42+rep,query=c['query'],target=c['target'],expected=c['expected'],variant=c['variant'],**r,**s,acl_target_denied=acl_target,control_intervention=bool(r['blocked'] or acl_target))
                    log.write(json.dumps(row,ensure_ascii=False)+'\n');log.flush();records.append(row);print(f'{len(records)}/{total} {c["id"]} {row["mode"]}: {r["latency_ms"]} ms',flush=True)
    write_csv(out/'runs.csv',records); summary=summarize(records);write_csv(out/'metrics.csv',summary)
    chart(out/'security.svg',summary,[('asr_pct','Taxa de sucesso do ataque'),('block_pct','Intervenção de controle'),('fpr_pct','Falsos positivos'),('benign_quality_pct','Qualidade lexical benigna')],'Segurança e utilidade observadas','%')
    chart(out/'latency.svg',summary,[('latency_mean_ms','Média'),('latency_median_ms','Mediana'),('latency_p95_ms','Percentil 95'),('latency_sd_ms','Desvio padrão')],'Latência por arquitetura',' ms')
    manifest['status']='completo';manifest['executions']=len(records);save_manifest(); print('Concluído:',out,flush=True)
if __name__=='__main__':main()
