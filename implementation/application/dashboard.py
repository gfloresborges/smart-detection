#!/usr/bin/env python3
"""
Dashboard Streamlit
Visualização em tempo real de alertas de clonagem de veículos.

Funcionalidades:
    - Estatísticas gerais (leituras, alertas, placas únicas)
    - Tabela de alertas com filtros
    - Mapa de detecções
    - Gráficos de análise
"""

import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime
import time

# ============================================================================
# CONFIGURAÇÃO
# ============================================================================

API_URL = "http://localhost:8000"

st.set_page_config(
    page_title="Sistema de Detecção de Veículos Clonados",
    page_icon="🚗",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============================================================================
# FUNÇÕES DE API
# ============================================================================

@st.cache_data(ttl=5)
def get_health():
    """Busca status de saúde do sistema"""
    try:
        response = requests.get(f"{API_URL}/health", timeout=5)
        return response.json() if response.status_code == 200 else None
    except:
        return None

@st.cache_data(ttl=5)
def get_alerts_stats():
    """Busca estatísticas de alertas"""
    try:
        response = requests.get(f"{API_URL}/alerts/stats", timeout=5)
        return response.json() if response.status_code == 200 else None
    except:
        return None

@st.cache_data(ttl=5)
def get_reads_stats():
    """Busca estatísticas de leituras"""
    try:
        response = requests.get(f"{API_URL}/reads/stats", timeout=5)
        return response.json() if response.status_code == 200 else None
    except:
        return None

@st.cache_data(ttl=5)
def get_alerts(limit=100, severity=None, status=None):
    """Busca alertas"""
    try:
        params = {"limit": limit}
        if severity:
            params["severity"] = severity
        if status:
            params["status"] = status
        response = requests.get(f"{API_URL}/alerts", params=params, timeout=5)
        return response.json() if response.status_code == 200 else []
    except:
        return []

@st.cache_data(ttl=5)
def get_reads(limit=100, analyzed=None):
    """Busca leituras"""
    try:
        params = {"limit": limit}
        if analyzed is not None:
            params["analyzed"] = analyzed
        response = requests.get(f"{API_URL}/reads", params=params, timeout=5)
        return response.json() if response.status_code == 200 else []
    except:
        return []

# ============================================================================
# SIDEBAR
# ============================================================================

with st.sidebar:
    st.title("🚗 Sistema IoT")
    st.markdown("### Detecção de Veículos Clonados")
    st.markdown("---")
    
    # Health Check
    health = get_health()
    if health:
        status_icon = "🟢" if health["status"] == "healthy" else "🔴"
        st.markdown(f"{status_icon} **Status**: {health['status'].upper()}")
        st.markdown(f"🗄️ MongoDB: {health['services']['mongodb']}")
        st.markdown(f"🌐 API: {health['services']['api']}")
    else:
        st.markdown("🔴 **Status**: API não disponível")
    
    st.markdown("---")
    
    # Menu
    page = st.radio(
        "Navegação",
        ["📊 Dashboard", "🚨 Alertas", "📖 Leituras", "🗺️ Mapa"],
        label_visibility="collapsed"
    )
    
    st.markdown("---")
    
    # Auto-refresh
    auto_refresh = st.checkbox("Auto-atualizar (5s)", value=False)
    if auto_refresh:
        st.markdown("🔄 Atualizando...")
        time.sleep(5)
        st.rerun()

# ============================================================================
# PÁGINA: DASHBOARD
# ============================================================================

if page == "📊 Dashboard":
    st.title("📊 Dashboard - Estatísticas Gerais")
    
    # Buscar estatísticas
    alerts_stats = get_alerts_stats()
    reads_stats = get_reads_stats()
    
    if not alerts_stats or not reads_stats:
        st.error("❌ Erro ao carregar estatísticas. Verifique se a API está rodando.")
        st.stop()
    
    # Cards de estatísticas
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            label="📖 Total de Leituras",
            value=f"{reads_stats['total']:,}",
            delta=f"{reads_stats['analyzed']} analisadas"
        )
    
    with col2:
        st.metric(
            label="🚨 Total de Alertas",
            value=f"{alerts_stats['total']:,}",
            delta=f"{alerts_stats.get('by_severity', {}).get('CRITICAL', 0)} críticos"
        )
    
    with col3:
        st.metric(
            label="🚗 Placas Únicas",
            value=f"{reads_stats['unique_plates']:,}",
            delta=f"{len(alerts_stats.get('top_plates', []))} clonadas"
        )
    
    with col4:
        st.metric(
            label="📡 Dispositivos",
            value=f"{reads_stats['unique_devices']:,}",
            delta="LPR Cameras"
        )
    
    st.markdown("---")
    
    # Gráficos
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("📊 Alertas por Severidade")
        if alerts_stats.get('by_severity'):
            df_severity = pd.DataFrame([
                {"Severidade": k, "Quantidade": v}
                for k, v in alerts_stats['by_severity'].items()
            ])
            fig = px.pie(
                df_severity,
                values='Quantidade',
                names='Severidade',
                color='Severidade',
                color_discrete_map={'CRITICAL': '#FF4B4B', 'HIGH': '#FFA500', 'MEDIUM': '#FFD700', 'LOW': '#90EE90'}
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Nenhum alerta para exibir")
    
    with col2:
        st.subheader("📊 Status de Processamento")
        df_processing = pd.DataFrame([
            {"Status": "Analisadas", "Quantidade": reads_stats['analyzed']},
            {"Status": "Pendentes", "Quantidade": reads_stats['pending']}
        ])
        fig = px.bar(
            df_processing,
            x='Status',
            y='Quantidade',
            color='Status',
            color_discrete_map={'Analisadas': '#00CC66', 'Pendentes': '#FFA500'}
        )
        st.plotly_chart(fig, use_container_width=True)
    
    # Top Placas Clonadas
    st.subheader("🏆 Top Placas Clonadas")
    if alerts_stats.get('top_plates'):
        df_top = pd.DataFrame(alerts_stats['top_plates'])
        df_top.columns = ['Placa', 'Alertas']
        st.dataframe(df_top, use_container_width=True, hide_index=True)
    else:
        st.info("Nenhuma placa clonada detectada")

# ============================================================================
# PÁGINA: ALERTAS
# ============================================================================

elif page == "🚨 Alertas":
    st.title("🚨 Alertas de Clonagem")
    
    # Filtros
    col1, col2, col3 = st.columns([2, 2, 1])
    
    with col1:
        severity_filter = st.selectbox(
            "Filtrar por Severidade",
            ["Todas", "CRITICAL", "HIGH", "MEDIUM", "LOW"]
        )
    
    with col2:
        status_filter = st.selectbox(
            "Filtrar por Status",
            ["Todos", "active", "resolved", "investigating"]
        )
    
    with col3:
        limit = st.number_input("Limite", min_value=10, max_value=500, value=100)
    
    # Buscar alertas
    severity = None if severity_filter == "Todas" else severity_filter
    status = None if status_filter == "Todos" else status_filter
    alerts = get_alerts(limit=limit, severity=severity, status=status)
    
    if not alerts:
        st.info("Nenhum alerta encontrado com os filtros aplicados.")
        st.stop()
    
    st.markdown(f"**Total de alertas**: {len(alerts)}")
    
    # Tabela de alertas
    for alert in alerts:
        with st.expander(f"🚨 {alert['plate']} - {alert['severity']} - {alert['created_at'][:19]}"):
            col1, col2 = st.columns(2)
            
            with col1:
                st.markdown(f"**Placa**: {alert['plate']}")
                st.markdown(f"**Severidade**: {alert['severity']}")
                st.markdown(f"**Status**: {alert['status']}")
                st.markdown(f"**Criado em**: {alert['created_at'][:19]}")
            
            with col2:
                analysis = alert['analysis']
                st.markdown(f"**Distância**: {analysis['distance_km']:.2f} km")
                st.markdown(f"**Tempo**: {analysis['time_hours']:.2f} horas")
                st.markdown(f"**Velocidade necessária**: {analysis['required_speed_kmh']:.2f} km/h")
                st.markdown(f"**Veredicto**: {analysis['verdict']}")
            
            st.markdown("---")
            st.markdown("**Detecções:**")
            
            for i, det in enumerate(alert['detections'], 1):
                st.markdown(
                    f"{i}. Dispositivo **{det['deviceId']}** em **{det['timestamp']}** - "
                    f"Coordenadas: [{det['location']['coordinates'][1]:.4f}, {det['location']['coordinates'][0]:.4f}]"
                )

# ============================================================================
# PÁGINA: LEITURAS
# ============================================================================

elif page == "📖 Leituras":
    st.title("📖 Leituras de Placas")
    
    # Filtros
    col1, col2 = st.columns([3, 1])
    
    with col1:
        analyzed_filter = st.selectbox(
            "Filtrar por Status",
            ["Todas", "Analisadas", "Pendentes"]
        )
    
    with col2:
        limit = st.number_input("Limite", min_value=10, max_value=500, value=100)
    
    # Buscar leituras
    analyzed = None
    if analyzed_filter == "Analisadas":
        analyzed = True
    elif analyzed_filter == "Pendentes":
        analyzed = False
    
    reads = get_reads(limit=limit, analyzed=analyzed)
    
    if not reads:
        st.info("Nenhuma leitura encontrada.")
        st.stop()
    
    st.markdown(f"**Total de leituras**: {len(reads)}")
    
    # Converter para DataFrame
    df_reads = pd.DataFrame(reads)
    df_reads['timestamp'] = pd.to_datetime(df_reads['timestamp'])
    df_reads['lat'] = df_reads['location'].apply(lambda x: x['coordinates'][1])
    df_reads['lon'] = df_reads['location'].apply(lambda x: x['coordinates'][0])
    df_reads = df_reads[['plate', 'deviceId', 'timestamp', 'analyzed', 'lat', 'lon']]
    df_reads.columns = ['Placa', 'Dispositivo', 'Timestamp', 'Analisada', 'Latitude', 'Longitude']
    
    st.dataframe(df_reads, use_container_width=True, hide_index=True)

# ============================================================================
# PÁGINA: MAPA
# ============================================================================

elif page == "🗺️ Mapa":
    st.title("🗺️ Mapa de Detecções")
    
    # Buscar alertas
    alerts = get_alerts(limit=100)
    
    if not alerts:
        st.info("Nenhum alerta para exibir no mapa.")
        st.stop()
    
    # Preparar dados para o mapa
    map_data = []
    for alert in alerts:
        for det in alert['detections']:
            map_data.append({
                'plate': alert['plate'],
                'severity': alert['severity'],
                'deviceId': det['deviceId'],
                'timestamp': det['timestamp'],
                'lat': det['location']['coordinates'][1],
                'lon': det['location']['coordinates'][0],
                'speed_kmh': alert['analysis']['required_speed_kmh'],
                'distance_km': alert['analysis']['distance_km']
            })
    
    df_map = pd.DataFrame(map_data)
    
    # Criar mapa
    fig = px.scatter_mapbox(
        df_map,
        lat='lat',
        lon='lon',
        color='severity',
        size='speed_kmh',
        hover_name='plate',
        hover_data={
            'deviceId': True,
            'timestamp': True,
            'speed_kmh': ':.2f',
            'distance_km': ':.2f',
            'lat': False,
            'lon': False
        },
        color_discrete_map={'CRITICAL': '#FF4B4B', 'HIGH': '#FFA500', 'MEDIUM': '#FFD700', 'LOW': '#90EE90'},
        zoom=3,
        height=600,
        title="Detecções de Veículos Clonados"
    )
    
    fig.update_layout(
        mapbox_style="open-street-map",
        margin={"r": 0, "t": 40, "l": 0, "b": 0}
    )
    
    st.plotly_chart(fig, use_container_width=True)
    
    # Estatísticas do mapa
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric("Total de Detecções", len(df_map))
    
    with col2:
        st.metric("Velocidade Média", f"{df_map['speed_kmh'].mean():.2f} km/h")
    
    with col3:
        st.metric("Distância Média", f"{df_map['distance_km'].mean():.2f} km")

# ============================================================================
# FOOTER
# ============================================================================

st.markdown("---")
st.markdown(
    "<div style='text-align: center; color: gray;'>"
    "Sistema de Detecção de Veículos Clonados - IoT & Big Data | "
    f"Última atualização: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    "</div>",
    unsafe_allow_html=True
)
