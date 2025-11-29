# Sistema de Detecção de Veículos Clonados - IoT & Big Data

Sistema completo de detecção de clonagem de veículos utilizando IoT, MQTT, MongoDB, análise de Big Data e Machine Learning.

## 📋 Visão Geral

O sistema detecta automaticamente veículos clonados através da análise de leituras de placas capturadas por câmeras LPR (License Plate Recognition) distribuídas geograficamente. Quando um veículo é detectado em dois locais distantes em um intervalo de tempo fisicamente impossível (velocidade > 120 km/h e distância > 500 km), um alerta de clonagem é gerado.

### Arquitetura

```
┌─────────────────┐
│   EDGE LAYER    │  Camera Simulator (Python)
│  Câmeras LPR    │  → Publica leituras via MQTT
└────────┬────────┘
         │ MQTT (1883)
         ↓
┌─────────────────┐
│   FOG LAYER     │  MQTT Consumer Service (Python)
│  Processamento  │  → Salva leituras no MongoDB
│    Local        │  → Marca como "não analisadas"
└────────┬────────┘
         │ MongoDB
         ↓
┌─────────────────┐
│  CLOUD LAYER    │  Analyzer Service (Python)
│   Análise de    │  → Busca leituras pendentes a cada 5s
│   Clonagem      │  → Compara pares de detecções
└────────┬────────┘  → Gera alertas de clonagem
         │
         ↓
┌─────────────────┐
│ APPLICATION     │  API REST (FastAPI) + Dashboard (Streamlit)
│     LAYER       │  → Visualização e consulta de dados
└─────────────────┘
```

## 🚀 Início Rápido (5 minutos)

### Pré-requisitos

- Python 3.9+
- Docker Desktop instalado e rodando
- Terminal/Bash

### Passo 1: Configurar Ambiente

```bash
cd implementation

# Criar ambiente virtual
python3 -m venv .venv
source .venv/bin/activate  # Linux/Mac
# .venv\Scripts\activate   # Windows

# Instalar dependências
pip install -r fog/requirements.txt
pip install -r application/requirements.txt
```

### Passo 2: Iniciar Infraestrutura (Docker)

```bash
# Subir MongoDB e Mosquitto MQTT
docker-compose up -d

# Verificar se os containers estão rodando
docker ps
```

Você deve ver:
- `iot-mongodb` (porta 27017)
- `iot-mosquitto` (porta 1883)

### Passo 3: Executar Teste End-to-End

```bash
# Executa teste completo: inicia serviços, simula câmeras, detecta clonagem
python3 test_end_to_end.py
```

**O que acontece:**
1. ✅ Verifica Docker Desktop
2. ✅ Limpa banco de dados
3. ✅ Inicia MQTT Consumer Service (Fog)
4. ✅ Inicia Analyzer Service (Cloud)
5. ✅ Inicia Camera Simulator (Edge) - 308 leituras em ~60s
6. 📊 Monitora processamento em tempo real
7. ✅ Valida 5 alertas de clonagem detectados
8. 🛑 Encerra serviços

**Saída esperada:**
```
📊 Leituras: 308/308 (+0) | 🚨 Total de alertas: 5 (+0) | ✅ Total analisado: 308 (+0)

🚨 ALERTAS DE CLONAGEM DETECTADOS
  🚨 AMZ0001 | CRITICAL | 392.1 km/h | 4058.3 km
  🚨 BVA5K77 | CRITICAL | 2694.3 km/h | 4690.3 km
  🚨 BLM9Z12 | CRITICAL | 2562.9 km/h | 4392.6 km
  🚨 RBR3L66 | CRITICAL | 599.3 km/h | 3654.3 km
  🚨 MCP4321 | CRITICAL | 409.4 km/h | 4616.2 km

✅ TESTE CONCLUÍDO
```

### Passo 4: Iniciar API e Dashboard

```bash
# Terminal 1: API REST
cd application
python3 -m uvicorn api_service:app --host 0.0.0.0 --port 8000

# Terminal 2: Dashboard Streamlit
cd application
streamlit run dashboard.py --server.port 8501
```

**Acesse:**
- 📊 Dashboard: http://localhost:8501
- 🌐 API Docs: http://localhost:8000/docs
- ✅ Health Check: http://localhost:8000/health

## 📁 Estrutura do Projeto

```
implementation/
├── docker-compose.yml           # Infraestrutura (MongoDB + Mosquitto)
├── test_end_to_end.py          # Teste automatizado completo
├── edge/
│   ├── camera_simulator.py     # Simula câmeras LPR publicando MQTT
│   ├── config.py               # Configurações do simulador
│   └── README.md
├── fog/
│   ├── mqtt_consumer_service.py # Consome MQTT e salva no MongoDB
│   ├── requirements.txt
│   └── mosquitto/
│       └── mosquitto.conf      # Configuração do broker MQTT
├── cloud/
│   ├── analyzer_service.py     # Analisa leituras e detecta clonagem
│   └── database/
│       └── mongo_init.js       # Schema e índices do MongoDB
└── application/
    ├── api_service.py          # API REST (FastAPI)
    ├── dashboard.py            # Dashboard Web (Streamlit)
    └── requirements.txt
```

## 🔧 Componentes Detalhados

### 1. Edge Layer - Camera Simulator

**Arquivo:** `edge/camera_simulator.py`

**Função:** Simula câmeras LPR distribuídas pelo Brasil capturando placas de veículos.

**Características:**
- Publica 308 leituras via MQTT
- Distribuição aleatória ao longo de 60 segundos (realista)
- 5 placas clonadas intencionais (AMZ0001, BVA5K77, BLM9Z12, RBR3L66, MCP4321)
- Localizações reais de cidades brasileiras
- Formato JSON com GeoJSON para coordenadas

**Executar manualmente:**
```bash
cd edge
python3 camera_simulator.py
```

### 2. Fog Layer - MQTT Consumer

**Arquivo:** `fog/mqtt_consumer_service.py`

**Função:** Consumir mensagens MQTT e persistir no MongoDB em tempo real.

**Características:**
- Event-driven (client.loop_forever())
- Salva com `analyzed: false`
- Latência < 100ms
- Não realiza análise (apenas persistência)

**Executar manualmente:**
```bash
cd fog
python3 mqtt_consumer_service.py > /tmp/consumer.log 2>&1 &
```

### 3. Cloud Layer - Analyzer Service

**Arquivo:** `cloud/analyzer_service.py`

**Função:** Analisa leituras periodicamente e detecta clonagem.

**Características:**
- Executa a cada 5 segundos
- Busca placas com leituras `analyzed: false`
- Compara TODAS as leituras da placa (não só pendentes)
- Calcula distância geodésica + fator de correção viário (1.3x)
- Calcula velocidade necessária
- Regras: velocidade > 120 km/h E distância > 500 km
- Marca leituras como `analyzed: true`

**Executar manualmente:**
```bash
cd cloud
python3 analyzer_service.py > /tmp/analyzer.log 2>&1 &
```

**Logs:**
- Consumer: `/tmp/consumer.log`
- Analyzer: `/tmp/analyzer.log`

### 4. Application Layer - API REST

**Arquivo:** `application/api_service.py`

**Tecnologia:** FastAPI + Uvicorn

**Endpoints:**

| Método | Endpoint | Descrição |
|--------|----------|-----------|
| GET | `/health` | Status do sistema |
| GET | `/alerts` | Lista alertas (filtros: severity, status, limit) |
| GET | `/alerts/stats` | Estatísticas de alertas |
| GET | `/alerts/{plate}` | Alertas de uma placa |
| GET | `/reads` | Lista leituras (filtros: plate, analyzed, limit) |
| GET | `/reads/stats` | Estatísticas de leituras |
| GET | `/reads/{plate}` | Leituras de uma placa |

**Documentação:** http://localhost:8000/docs (Swagger UI automático)

**Exemplo de uso:**
```bash
# Buscar alertas críticos
curl "http://localhost:8000/alerts?severity=CRITICAL"

# Estatísticas
curl "http://localhost:8000/alerts/stats"

# Alertas de uma placa
curl "http://localhost:8000/alerts/AMZ0001"
```

### 5. Application Layer - Dashboard

**Arquivo:** `application/dashboard.py`

**Tecnologia:** Streamlit + Plotly

**Páginas:**
1. **📊 Dashboard** - Visão geral (métricas, gráficos)
2. **🚨 Alertas** - Lista detalhada com filtros
3. **📖 Leituras** - Tabela de todas as leituras
4. **🗺️ Mapa** - Visualização geográfica das detecções

**Funcionalidades:**
- Auto-refresh a cada 5s (opcional)
- Gráficos interativos
- Filtros dinâmicos
- Mapa com OpenStreetMap

## 🗄️ Banco de Dados (MongoDB)

### Collections

#### `reads` - Leituras de Placas
```json
{
  "deviceId": "12345",
  "plate": "ABC1234",
  "timestamp": "2025-11-26T10:30:00Z",
  "location": {
    "type": "Point",
    "coordinates": [-46.6333, -23.5505]  // [longitude, latitude]
  },
  "analyzed": false
}
```

**Índices:**
- `idx_plate`: {plate: 1, timestamp: 1}
- `idx_analyzed_plate`: {analyzed: 1, plate: 1}
- `idx_timestamp`: {timestamp: -1}
- `idx_location`: {location: "2dsphere"}

#### `alerts` - Alertas de Clonagem
```json
{
  "plate": "AMZ0001",
  "severity": "CRITICAL",
  "status": "active",
  "created_at": "2025-11-26T10:35:00Z",
  "detections": [
    {
      "deviceId": "55512",
      "timestamp": "2025-11-15T18:44:01Z",
      "location": {...}
    },
    {
      "deviceId": "16151",
      "timestamp": "2025-11-16T05:05:05Z",
      "location": {...}
    }
  ],
  "analysis": {
    "distance_km": 4058.3,
    "time_hours": 10.35,
    "required_speed_kmh": 392.1,
    "verdict": "CLONED",
    "road_factor": 1.3,
    "threshold_speed": 120.0,
    "threshold_distance": 500.0
  }
}
```

**Índices:**
- `idx_plate`: {plate: 1}
- `idx_created_at`: {created_at: -1}
- `idx_severity`: {severity: 1, status: 1}

## 🧪 Testes

### Teste End-to-End Automatizado

```bash
python3 test_end_to_end.py
```

**O que é testado:**
1. ✅ Conexão Docker
2. ✅ Containers rodando
3. ✅ Limpeza do banco
4. ✅ Inicialização dos serviços
5. ✅ Simulação de 308 leituras
6. ✅ Processamento assíncrono
7. ✅ Detecção de 5 clonagens
8. ✅ Validação de alertas

### Teste Manual por Componente

```bash
# 1. Testar Consumer (deixar rodando)
cd fog
python3 mqtt_consumer_service.py

# 2. Testar Analyzer (deixar rodando em outro terminal)
cd cloud
python3 analyzer_service.py

# 3. Testar Simulator (executa e finaliza)
cd edge
python3 camera_simulator.py

# 4. Verificar MongoDB
docker exec iot-mongodb mongosh --eval 'db.getSiblingDB("vehicle_monitoring").reads.countDocuments()'
docker exec iot-mongodb mongosh --eval 'db.getSiblingDB("vehicle_monitoring").alerts.find().pretty()'
```

## 🔍 Troubleshooting

### Problema: Docker não está rodando
```bash
# Verificar se Docker Desktop está aberto
docker ps

# Se não estiver, abrir Docker Desktop e aguardar inicialização
```

### Problema: Porta já em uso
```bash
# Verificar processos nas portas
lsof -i :27017  # MongoDB
lsof -i :1883   # Mosquitto
lsof -i :8000   # API
lsof -i :8501   # Dashboard

# Matar processos
kill -9 <PID>
```

### Problema: Serviços não detectam clonagem
```bash
# Verificar logs
tail -f /tmp/consumer.log
tail -f /tmp/analyzer.log

# Verificar se há leituras no banco
docker exec iot-mongodb mongosh --eval 'db.getSiblingDB("vehicle_monitoring").reads.countDocuments()'

# Verificar se há leituras não analisadas
docker exec iot-mongodb mongosh --eval 'db.getSiblingDB("vehicle_monitoring").reads.countDocuments({analyzed: false})'
```

### Problema: API não conecta ao MongoDB
```bash
# Verificar se MongoDB está acessível
docker exec iot-mongodb mongosh --eval 'db.adminCommand({ping: 1})'

# Reiniciar containers
docker-compose restart
```

### Limpar tudo e recomeçar
```bash
# Parar serviços Python
pkill -f mqtt_consumer_service
pkill -f analyzer_service
pkill -f camera_simulator
pkill -f uvicorn
pkill -f streamlit

# Parar e remover containers
docker-compose down -v

# Recriar
docker-compose up -d

# Executar teste
python3 test_end_to_end.py
```

## 📊 Dados de Teste

O sistema inclui dados de teste com 5 placas clonadas intencionais:

| Placa | Detecção 1 | Detecção 2 | Distância | Tempo | Velocidade |
|-------|------------|------------|-----------|-------|------------|
| AMZ0001 | Manaus | Porto Alegre | 4058 km | 10.4h | 392 km/h |
| BVA5K77 | Curitiba | Belém | 4690 km | 1.7h | 2694 km/h |
| BLM9Z12 | Porto Alegre | Belém | 4392 km | 1.7h | 2562 km/h |
| RBR3L66 | São Paulo | Manaus | 3654 km | 6.1h | 599 km/h |
| MCP4321 | Rio de Janeiro | Porto Alegre | 4616 km | 11.3h | 409 km/h |

**Todas excedem os limites:**
- ✅ Velocidade > 120 km/h
- ✅ Distância > 500 km

## 🎓 Conceitos Aplicados

### IoT (Internet das Coisas)
- **Edge Computing**: Câmeras LPR capturando dados localmente
- **MQTT Protocol**: Comunicação leve e eficiente entre dispositivos
- **Fog Computing**: Processamento intermediário (Consumer Service)
- **Cloud Computing**: Análise centralizada (Analyzer Service)

### Big Data
- **Volume**: 308+ leituras processadas
- **Velocidade**: Processamento em tempo real (< 100ms)
- **Variedade**: Dados estruturados (JSON) + geoespaciais (GeoJSON)
- **Veracidade**: Validação de schemas MongoDB

### Machine Learning / IA
- **Detecção de Anomalias**: Identificação de padrões impossíveis
- **Análise Geoespacial**: Cálculo de distâncias geodésicas
- **Regras de Negócio**: Limites de velocidade e distância
- **Classificação**: Severidade dos alertas (CRITICAL/HIGH/MEDIUM/LOW)

### Arquitetura de Microserviços
- **Separação de Responsabilidades**: Cada serviço tem função única
- **Comunicação Assíncrona**: MQTT + Polling periódico
- **Resiliência**: Serviços independentes, sem dependências temporais
- **Escalabilidade**: Cada camada pode escalar separadamente

## 📝 Requisitos do Projeto

- [x] Sistema IoT completo (Edge, Fog, Cloud)
- [x] Protocolo MQTT para comunicação
- [x] Banco de dados NoSQL (MongoDB)
- [x] Processamento de Big Data
- [x] Aplicação de IA para detecção
- [x] API REST para acesso aos dados
- [x] Dashboard para visualização
- [x] Documentação completa
- [x] Código versionado (Git)
- [x] Testes automatizados


