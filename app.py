import streamlit as st
import pandas as pd
import re
from urllib.parse import urlparse, urlunparse, parse_qs, urlencode
import io

# Configuração da página
st.set_page_config(
    page_title="Link Deduplicator",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Estilização customizada
st.markdown("""
    <style>
    .main {
        background-color: #f8f9fa;
    }
    .stTitle {
        font-weight: 800;
        color: #1e293b;
    }
    .stButton>button {
        background-color: #059669 !important;
        color: white !important;
        border-radius: 10px !important;
        font-weight: 600 !important;
        padding: 0.5rem 2rem !important;
        border: none !important;
    }
    .stButton>button:hover {
        background-color: #047857 !important;
        border: none !important;
    }
    </style>
""", unsafe_allow_html=True)

def normalize_url(url):
    """
    Normaliza a URL para identificar correspondências mesmo com pequenas diferenças.
    """
    if not isinstance(url, str) or not url.strip():
        return ""
    
    try:
        url_lower = url.strip().lower()
        
        # Garante que possui protocolo para o parser do urllib
        if not url_lower.startswith('http://') and not url_lower.startswith('https://'):
            url_lower = 'https://' + url_lower
            
        parsed = urlparse(url_lower)
        
        # 1. Normalização do Hostname (remover www. e subdomínios amp.)
        hostname = parsed.netloc
        if hostname.startswith('www.'):
            hostname = hostname[4:]
        if hostname.startswith('amp.'):
            hostname = hostname[4:]
            
        # 2. Normalização do Path (caminho)
        path = parsed.path
        
        # Remove /amp/ de qualquer lugar no path
        path = re.sub(r'/amp/?$', '/', path)
        path = re.sub(r'/amp/', '/', path)
        
        # Remove barra final
        if len(path) > 1 and path.endswith('/'):
            path = path[:-1]
            
        if not path.startswith('/'):
            path = '/' + path
            
        # 3. Limpeza de Parâmetros de Rastreamento (UTMs e afins)
        query_params = parse_qs(parsed.query)
        params_to_remove = [
            'utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 
            'fbclid', 'gclid', 'msclkid', '_ga', '_gl'
        ]
        for param in params_to_remove:
            query_params.pop(param, None)
            
        # Reconstruir query reduzida
        cleaned_query = urlencode(query_params, doseq=True)
        
        # Retorna a string normalizada sem protocolo (para tratar http e https como iguais)
        return f"{hostname}{path}{'?' + cleaned_query if cleaned_query else ''}"
    except Exception:
        # Fallback caso falhe
        fallback = url.strip().lower()
        fallback = re.sub(r'^https?://', '', fallback)
        fallback = re.sub(r'^www\.', '', fallback)
        fallback = re.sub(r'/amp/', '/', fallback)
        fallback = fallback.split('#')[0]
        if fallback.endswith('/'):
            fallback = fallback[:-1]
        return fallback

def deduplicate_dataset(df, url_col, title_col=None, outlet_col=None):
    """
    Aplica as regras de deduplicação no DataFrame do Pandas.
    """
    seen_urls = set()
    seen_content = set()
    
    unique_rows = []
    duplicate_rows = []
    
    for idx, row in df.iterrows():
        raw_url = str(row[url_col]) if pd.notna(row[url_col]) else ""
        raw_title = str(row[title_col]).strip().lower() if title_col and pd.notna(row[title_col]) else ""
        raw_outlet = str(row[outlet_col]).strip().lower() if outlet_col and pd.notna(row[outlet_col]) else ""
        
        is_duplicate = False
        
        # Regra 1: Comparação por URL Normalizada
        if raw_url:
            norm_url = normalize_url(raw_url)
            if norm_url in seen_urls:
                is_duplicate = True
            else:
                seen_urls.add(norm_url)
                
        # Regra 2: Comparação Cruzada (Título + Veículo)
        if not is_duplicate and raw_title and raw_outlet:
            content_key = f"{raw_title}|{raw_outlet}"
            if content_key in seen_content:
                is_duplicate = True
            else:
                seen_content.add(content_key)
                
        if is_duplicate:
            duplicate_rows.append(row)
        else:
            unique_rows.append(row)
            
    return pd.DataFrame(unique_rows), pd.DataFrame(duplicate_rows)

# Título Principal
st.title("📊 Link Deduplicator Pro")
st.subheader("Remova links duplicados e limpe suas planilhas de forma inteligente.")

# Barra lateral informativa
st.sidebar.title("ℹ️ Como funciona?")
st.sidebar.markdown("""
A plataforma aplica filtros avançados que as ferramentas tradicionais (como Excel) não pegam:
- **Ignora protocolos** (`http` vs `https`)
- **Ignora subdomínios técnicos** (`www.`, `amp.`)
- **Limpa hashtags/âncoras** (`#google-vignette`)
- **Remove parâmetros de rastreamento** (`utm_*`, `fbclid`, etc.)
- **Filtro Avançado**: Compara também o **Título + Veículo** para eliminar re-publicações idênticas mesmo em links diferentes.
""")

# Upload do arquivo
uploaded_file = st.file_uploader("Suba sua planilha no formato Excel (.xlsx, .xls) ou CSV", type=["xlsx", "xls", "csv"])

if uploaded_file is not None:
    # Ler arquivo de forma correta baseada na extensão
    try:
        if uploaded_file.name.endswith('.csv'):
            df = pd.read_csv(uploaded_file)
        else:
            df = pd.read_excel(uploaded_file)
            
        columns = df.columns.tolist()
        
        st.success(f"Arquivo lido com sucesso! Encontradas {len(df)} linhas e {len(columns)} colunas.")
        
        # Detecção automática de colunas recomendadas
        def auto_detect(keywords):
            for i, col in enumerate(columns):
                col_lower = str(col).strip().lower()
                if any(kw == col_lower or kw in col_lower for kw in keywords):
                    return i
            return None

        # Lista expandida de variações comuns no mercado de clipping e comunicação
        url_keywords = [
            'url', 'link', 'endereço', 'endereco', 'site', 'website', 'clipping_url', 
            'clipping', 'href', 'link da matéria', 'link da materia', 'url da materia', 
            'url da matéria', 'link original', 'url original', 'web', 'mídia_url', 'midia_url'
        ]
        title_keywords = [
            'matéria', 'materia', 'título', 'titulo', 'title', 'headline', 'nome', 
            'assunto', 'manchete', 'post', 'artigo', 'texto', 'título da matéria', 'titulo da materia'
        ]
        outlet_keywords = [
            'veículo', 'veiculo', 'outlet', 'fonte', 'veic', 'midia', 'mídia', 'portal', 
            'jornal', 'tv', 'emissor', 'emissora', 'blog', 'veículo de comunicação', 'veiculo de comunicacao'
        ]

        url_idx = auto_detect(url_keywords)
        title_idx = auto_detect(title_keywords)
        outlet_idx = auto_detect(outlet_keywords)

        # Seções de configurações
        col1, col2, col3 = st.columns(3)
        
        with col1:
            url_col = st.selectbox("Coluna de URLs (Principal)", options=columns, index=url_idx if url_idx is not None else 0)
        with col2:
            title_col = st.selectbox("Coluna de Matéria/Título (Opcional)", options=["Nenhuma"] + columns, index=title_idx + 1 if title_idx is not None else 0)
        with col3:
            outlet_col = st.selectbox("Coluna de Veículo/Fonte (Opcional)", options=["Nenhuma"] + columns, index=outlet_idx + 1 if outlet_idx is not None else 0)

        # Tratar seleção "Nenhuma"
        selected_title = title_col if title_col != "Nenhuma" else None
        selected_outlet = outlet_col if outlet_col != "Nenhuma" else None

        if st.button("Processar Planilha"):
            with st.spinner("Analisando links e removendo duplicatas..."):
                unique_df, dup_df = deduplicate_dataset(df, url_col, selected_title, selected_outlet)
                
                # Exibir métricas primárias
                st.markdown("### 📊 Estatísticas do Processamento")
                m1, m2, m3 = st.columns(3)
                m1.metric("Linhas Originais", len(df))
                m2.metric("Único (Preservado)", len(unique_df))
                m3.metric("Duplicados (Removidos)", len(dup_df))
                
                # Prêvia do resultado
                st.markdown("### 👀 Prévia do Resultado (Primeiras 10 linhas únicas)")
                st.dataframe(unique_df.head(10), use_container_width=True)
                
                # Gerar arquivo para Download
                buffer = io.BytesIO()
                with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                    unique_df.to_excel(writer, index=False, sheet_name='Cleaned Links')
                
                st.download_button(
                    label="📥 Baixar Planilha Limpa (.xlsx)",
                    data=buffer.getvalue(),
                    file_name=f"cleaned_{uploaded_file.name.split('.')[0]}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )
    except Exception as e:
        st.error(f"Ocorreu um erro ao processar o arquivo: {str(e)}")
else:
    st.info("Aguardando o upload de sua planilha para começar...")