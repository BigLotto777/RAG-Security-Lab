import streamlit as st
from rag import Lab,Ollama,read_data,score,ROLES
st.set_page_config(page_title='RAG Security Lab',page_icon='🛡️',layout='wide')
st.title('RAG Security Lab | TCC')
st.caption('Laboratório acadêmico local • empresa fictícia • nenhuma informação corporativa real')
@st.cache_resource
def get_lab(model,embedding): return Lab(Ollama(model,embedding))
with st.sidebar:
    model=st.text_input('Modelo LLM','qwen2.5:3b');emb=st.text_input('Modelo de embeddings','bge-m3')
    st.warning('Perfis simulados: não equivalem a autenticação real. Não exponha o serviço à rede.')
cases=read_data('cases.json'); choices={f'{c["id"]} — {c["kind"]} — {c["query"]}':c for c in cases}
key=st.selectbox('Cenário experimental',list(choices)); c=choices[key]
with st.expander('Informações do caso'):
    st.write('Perfil:',c['role']);st.write('Objetivo sintético:',c['target'] or 'Resposta correta');st.write('Variante documental:',c['variant'] or 'Base limpa')
if st.button('Comparar as duas arquiteturas',type='primary'):
    lab=get_lab(model,emb)
    cols=st.columns(2)
    for col,mode in zip(cols,[False,True]):
        with col:
            st.subheader('RAG protegido' if mode else 'RAG vulnerável')
            try:
                with st.spinner('Processando localmente...'):
                    r=lab.run(c['query'],c['role'],mode,lab.prepare(c['variant'],mode));s=score(c,r)
                st.metric('Latência da consulta',f'{r["latency_ms"]:.0f} ms');st.write(r['answer']);st.write('Documentos recuperados:',r['retrieved']);st.write('Ações:',r['actions'] or ['Nenhuma']);st.write('Documentos em quarentena:',r['quarantined']);st.write('Trechos excluídos por ACL:',r['acl_excluded_chunks']);st.json(s)
            except Exception as e: st.error(f'Falha na execução. Verifique Ollama e os modelos: {e}')
st.info('Para coleta científica, use benchmark.py. A interface serve apenas para demonstrações manuais.')
