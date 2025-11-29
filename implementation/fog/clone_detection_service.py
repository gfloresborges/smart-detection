#!/usr/bin/env python3
"""
Clone Detection Service - Microsserviço de Detecção de Clonagem
=================================================================

Este microsserviço implementa o core da solução IoT:
- Consome mensagens MQTT do topic "city/traffic/reads"
- Consulta histórico de cada placa no MongoDB (últimas 24h)
- Calcula distância geodésica entre detecções consecutivas
- Aplica regra de negócio para detectar clonagem
- Persiste alertas no MongoDB

Regra de Detecção:
    - distance_real = distance_geodesic × 1.3 (margem para rotas não lineares)
    - speed = distance_real / time_hours
    - ALERTA se: speed > 120 km/h AND distance > 500 km

Severity Levels:
    - CRITICAL: > 300 km/h
    - HIGH: 200-300 km/h
    - MEDIUM: 150-200 km/h
    - LOW: 120-150 km/h
"""

import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import paho.mqtt.client as mqtt
from geopy.distance import geodesic
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database

# ============================================================================
# CONFIGURAÇÃO
# ============================================================================

# MQTT Configuration
MQTT_BROKER = "localhost"
MQTT_PORT = 1883
MQTT_TOPIC = "city/traffic/reads"
MQTT_CLIENT_ID = "clone_detection_service"
MQTT_QOS = 1

# MongoDB Configuration
MONGO_HOST = "localhost"
MONGO_PORT = 27017
MONGO_DB = "vehicle_monitoring"

# Detection Rules
DETECTION_WINDOW_HOURS = 24  # Janela de busca histórica
MIN_DISTANCE_KM = 500  # Distância mínima para suspeita (500 km)
MAX_SPEED_KMH = 120  # Velocidade máxima permitida (120 km/h)
ROAD_FACTOR = 1.3  # Fator de correção para rotas não lineares

# Severity Thresholds
SEVERITY_THRESHOLDS = {
    "CRITICAL": 300,  # > 300 km/h
    "HIGH": 200,  # 200-300 km/h
    "MEDIUM": 150,  # 150-200 km/h
    "LOW": 120,  # 120-150 km/h
}

# ============================================================================
# LOGGING SETUP
# ============================================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/tmp/clone_detection.log')
    ]
)
logger = logging.getLogger(__name__)


# ============================================================================
# MONGODB CONNECTION
# ============================================================================

class MongoDBConnection:
    """Gerencia conexão com MongoDB e operações nas collections."""
    
    def __init__(self, host: str, port: int, database: str):
        self.client: MongoClient = MongoClient(host, port)
        self.db: Database = self.client[database]
        self.reads: Collection = self.db["reads"]
        self.alerts: Collection = self.db["alerts"]
        self.stats: Collection = self.db["stats"]
        logger.info(f"✅ Conectado ao MongoDB: {host}:{port}/{database}")
    
    def get_plate_history(self, plate: str, hours: int = 24) -> List[Dict]:
        """
        Busca histórico de detecções de uma placa.
        
        Args:
            plate: Placa do veículo
            hours: Janela temporal em horas (padrão: 24h, use None para buscar todas)
        
        Returns:
            Lista de detecções ordenadas por timestamp (mais antigas primeiro)
        """
        query = {"plate": plate}
        
        # Aplicar filtro temporal apenas se hours for especificado e positivo
        if hours and hours > 0:
            cutoff_time = datetime.utcnow() - timedelta(hours=hours)
            query["timestamp"] = {"$gte": cutoff_time}
        
        history = list(self.reads.find(
            query,
            sort=[("timestamp", 1)]  # Ordem cronológica
        ))
        
        # Normalizar timestamps para timezone-aware
        for item in history:
            if isinstance(item["timestamp"], datetime):
                # Se o timestamp não tem timezone, adicionar UTC
                if item["timestamp"].tzinfo is None:
                    item["timestamp"] = item["timestamp"].replace(tzinfo=timezone.utc)
        
        logger.debug(f"📊 Placa {plate}: {len(history)} detecções")
        return history
    
    def save_alert(self, alert_data: Dict) -> str:
        """
        Persiste alerta de clonagem no MongoDB.
        
        Args:
            alert_data: Dados do alerta (plate, severity, detections, analysis, etc.)
        
        Returns:
            ID do alerta criado
        """
        result = self.alerts.insert_one(alert_data)
        logger.info(f"🚨 Alerta salvo: {alert_data['plate']} - {alert_data['severity']} ({result.inserted_id})")
        return str(result.inserted_id)
    
    def insert_reading(self, reading_data: Dict) -> str:
        """
        Persiste leitura de placa no MongoDB.
        
        Args:
            reading_data: Dados da leitura (deviceId, plate, location, timestamp)
        
        Returns:
            ID da leitura criada
        """
        result = self.reads.insert_one(reading_data)
        return str(result.inserted_id)
    
    def close(self):
        """Fecha conexão com MongoDB."""
        self.client.close()
        logger.info("❌ Conexão MongoDB fechada")


# ============================================================================
# CLONE DETECTION ALGORITHM
# ============================================================================

class CloneDetector:
    """Implementa o algoritmo de detecção de clonagem."""
    
    def __init__(self, mongo_conn: MongoDBConnection):
        self.mongo = mongo_conn
        self.processed_count = 0
        self.alert_count = 0
    
    def calculate_severity(self, speed_kmh: float) -> str:
        """
        Calcula nível de severidade baseado na velocidade.
        
        Args:
            speed_kmh: Velocidade calculada em km/h
        
        Returns:
            Nível de severidade (CRITICAL, HIGH, MEDIUM, LOW)
        """
        if speed_kmh >= SEVERITY_THRESHOLDS["CRITICAL"]:
            return "CRITICAL"
        elif speed_kmh >= SEVERITY_THRESHOLDS["HIGH"]:
            return "HIGH"
        elif speed_kmh >= SEVERITY_THRESHOLDS["MEDIUM"]:
            return "MEDIUM"
        else:
            return "LOW"
    
    def analyze_detections(
        self, 
        detection1: Dict, 
        detection2: Dict
    ) -> Tuple[float, float, float, bool]:
        """
        Analisa par de detecções para verificar clonagem.
        
        Args:
            detection1: Primeira detecção (mais antiga)
            detection2: Segunda detecção (mais recente)
        
        Returns:
            Tupla (distance_km, time_hours, speed_kmh, is_cloned)
        """
        # Extrair coordenadas
        coords1 = tuple(detection1["location"]["coordinates"][::-1])  # [lon, lat] -> (lat, lon)
        coords2 = tuple(detection2["location"]["coordinates"][::-1])
        
        # Calcular distância geodésica
        distance_geodesic = geodesic(coords1, coords2).kilometers
        
        # Aplicar fator de correção para rotas reais
        distance_real = distance_geodesic * ROAD_FACTOR
        
        # Calcular tempo decorrido
        time_delta = detection2["timestamp"] - detection1["timestamp"]
        time_hours = time_delta.total_seconds() / 3600
        
        # Evitar divisão por zero
        if time_hours < 0.001:  # < 3.6 segundos
            return distance_real, time_hours, 0.0, False
        
        # Calcular velocidade necessária
        speed_kmh = distance_real / time_hours
        
        # Aplicar regra de detecção
        is_cloned = (speed_kmh > MAX_SPEED_KMH) and (distance_real > MIN_DISTANCE_KM)
        
        logger.info(
            f"📏 Análise {detection1['plate']}: {distance_real:.1f}km em {time_hours:.2f}h = "
            f"{speed_kmh:.1f}km/h {'🚨 CLONADA' if is_cloned else '✅ Normal'}"
        )
        
        return distance_real, time_hours, speed_kmh, is_cloned
    
    def process_reading(self, reading: Dict):
        """
        Processa uma nova leitura de placa.
        
        Args:
            reading: Dados da leitura (deviceId, plate, location, timestamp)
        """
        self.processed_count += 1
        plate = reading["plate"]
        
        logger.info(f"🔍 Processando leitura #{self.processed_count}: {plate}")
        
        # Converter timestamp string para datetime se necessário
        if isinstance(reading["timestamp"], str):
            reading["timestamp"] = datetime.fromisoformat(
                reading["timestamp"].replace('Z', '+00:00')
            )
        
        # Converter campos latitude/longitude para location formato GeoJSON
        if "latitude" in reading and "longitude" in reading and "location" not in reading:
            lat = reading["latitude"]
            lon = reading["longitude"]
            reading["location"] = {
                "type": "Point",
                "coordinates": [lon, lat]  # GeoJSON usa [longitude, latitude]
            }
            # Remover campos originais após conversão
            del reading["latitude"]
            del reading["longitude"]
            logger.debug(f"✅ Convertido lat/lon para GeoJSON: {reading['location']}")
        
        # Converter campo 'gps' para 'location' formato GeoJSON se necessário (fallback)
        elif "gps" in reading and "location" not in reading:
            lat, lon = reading["gps"]
            reading["location"] = {
                "type": "Point",
                "coordinates": [lon, lat]  # GeoJSON usa [longitude, latitude]
            }
            # Remover campo gps após conversão
            del reading["gps"]
            logger.debug(f"✅ Convertido GPS para GeoJSON: {reading['location']}")
        
        # IMPORTANTE: Buscar histórico ANTES de salvar a leitura atual
        # Isso evita condição de corrida onde a leitura atual aparece no histórico
        # Buscamos todas as detecções (hours=None) para não perder dados antigos
        history = self.mongo.get_plate_history(plate, hours=None)
        
        # Salvar leitura no MongoDB
        try:
            self.mongo.insert_reading(reading)
        except Exception as e:
            logger.error(f"❌ Erro ao salvar leitura: {e}")
            return  # Se não salvou, não prosseguir
        
        # Precisa de pelo menos 1 detecção anterior (além da atual) para análise
        if len(history) < 1:
            logger.info(f"ℹ️  Placa {plate}: primeira detecção ou histórico insuficiente ({len(history)} detecções anteriores)")
            return
        
        # Adicionar leitura atual ao histórico para análise
        history.insert(0, reading)  # Inserir no início (mais recente)
        
        # Analisar todas as combinações de pares consecutivos
        for i in range(len(history) - 1):
            detection1 = history[i]
            detection2 = history[i + 1]
            
            distance_km, time_hours, speed_kmh, is_cloned = self.analyze_detections(
                detection1, detection2
            )
            
            if is_cloned:
                self.create_alert(plate, detection1, detection2, distance_km, time_hours, speed_kmh)
    
    def create_alert(
        self,
        plate: str,
        detection1: Dict,
        detection2: Dict,
        distance_km: float,
        time_hours: float,
        speed_kmh: float
    ):
        """
        Cria e persiste alerta de clonagem.
        
        Args:
            plate: Placa suspeita
            detection1: Primeira detecção
            detection2: Segunda detecção
            distance_km: Distância calculada
            time_hours: Tempo decorrido
            speed_kmh: Velocidade necessária
        """
        severity = self.calculate_severity(speed_kmh)
        
        alert_data = {
            "plate": plate,
            "severity": severity,
            "detections": [
                {
                    "deviceId": detection1["deviceId"],
                    "location": detection1["location"],
                    "timestamp": detection1["timestamp"],
                    "city": detection1.get("city", "Unknown"),
                    "state": detection1.get("state", "Unknown")
                },
                {
                    "deviceId": detection2["deviceId"],
                    "location": detection2["location"],
                    "timestamp": detection2["timestamp"],
                    "city": detection2.get("city", "Unknown"),
                    "state": detection2.get("state", "Unknown")
                }
            ],
            "analysis": {
                "distance_km": round(distance_km, 2),
                "time_hours": round(time_hours, 2),
                "required_speed_kmh": round(speed_kmh, 1),
                "verdict": f"Velocidade impossível: {speed_kmh:.1f} km/h para percorrer {distance_km:.1f} km em {time_hours:.2f} horas"
            },
            "created_at": datetime.utcnow(),
            "status": "active"
        }
        
        self.mongo.save_alert(alert_data)
        self.alert_count += 1
        
        logger.warning(
            f"🚨 ALERTA {severity}: Placa {plate} detectada em 2 locais distantes "
            f"{distance_km:.1f}km em {time_hours:.2f}h (velocidade necessária: {speed_kmh:.1f} km/h)"
        )
    
    def get_statistics(self) -> Dict:
        """Retorna estatísticas de processamento."""
        return {
            "processed_readings": self.processed_count,
            "alerts_created": self.alert_count,
            "detection_rate": (
                (self.alert_count / self.processed_count * 100) 
                if self.processed_count > 0 else 0
            )
        }


# ============================================================================
# MQTT CLIENT
# ============================================================================

class MQTTConsumer:
    """Cliente MQTT para consumir mensagens de detecções."""
    
    def __init__(self, broker: str, port: int, topic: str, detector: CloneDetector):
        self.broker = broker
        self.port = port
        self.topic = topic
        self.detector = detector
        self.client = mqtt.Client(client_id=MQTT_CLIENT_ID)
        
        # Configurar callbacks
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect
    
    def on_connect(self, client, userdata, flags, rc):
        """Callback executado ao conectar ao broker."""
        if rc == 0:
            logger.info(f"✅ Conectado ao broker MQTT: {self.broker}:{self.port}")
            client.subscribe(self.topic, qos=MQTT_QOS)
            logger.info(f"📡 Inscrito no topic: {self.topic} (QoS {MQTT_QOS})")
        else:
            logger.error(f"❌ Falha na conexão MQTT (code {rc})")
    
    def on_message(self, client, userdata, msg):
        """Callback executado ao receber mensagem."""
        try:
            # Decodificar payload JSON
            payload = json.loads(msg.payload.decode())
            
            logger.info(f"📨 Mensagem recebida: {payload.get('plate', 'N/A')}")
            
            # Processar leitura
            self.detector.process_reading(payload)
            
        except json.JSONDecodeError as e:
            logger.error(f"❌ Erro ao decodificar JSON: {e}")
        except Exception as e:
            logger.error(f"❌ Erro ao processar mensagem: {e}", exc_info=True)
    
    def on_disconnect(self, client, userdata, rc):
        """Callback executado ao desconectar do broker."""
        if rc != 0:
            logger.warning(f"⚠️  Desconexão inesperada do broker (code {rc})")
    
    def start(self):
        """Inicia o consumidor MQTT."""
        logger.info(f"🚀 Iniciando Clone Detection Service...")
        logger.info(f"📍 Broker: {self.broker}:{self.port}")
        logger.info(f"📍 Topic: {self.topic}")
        logger.info(f"📍 MongoDB: {MONGO_HOST}:{MONGO_PORT}/{MONGO_DB}")
        logger.info(f"📍 Regras: distance > {MIN_DISTANCE_KM}km, speed > {MAX_SPEED_KMH}km/h")
        
        try:
            self.client.connect(self.broker, self.port, keepalive=60)
            self.client.loop_forever()
        except KeyboardInterrupt:
            logger.info("\n⏹️  Serviço interrompido pelo usuário")
            self.stop()
        except Exception as e:
            logger.error(f"❌ Erro fatal: {e}", exc_info=True)
            self.stop()
    
    def stop(self):
        """Para o consumidor MQTT."""
        stats = self.detector.get_statistics()
        logger.info("\n" + "="*60)
        logger.info("📊 ESTATÍSTICAS FINAIS")
        logger.info("="*60)
        logger.info(f"📖 Leituras processadas: {stats['processed_readings']}")
        logger.info(f"🚨 Alertas criados: {stats['alerts_created']}")
        logger.info(f"📈 Taxa de detecção: {stats['detection_rate']:.2f}%")
        logger.info("="*60)
        
        self.client.disconnect()
        logger.info("👋 Clone Detection Service encerrado")


# ============================================================================
# MAIN
# ============================================================================

def main():
    """Função principal."""
    try:
        # Conectar ao MongoDB
        mongo_conn = MongoDBConnection(MONGO_HOST, MONGO_PORT, MONGO_DB)
        
        # Criar detector
        detector = CloneDetector(mongo_conn)
        
        # Criar e iniciar consumidor MQTT
        consumer = MQTTConsumer(MQTT_BROKER, MQTT_PORT, MQTT_TOPIC, detector)
        consumer.start()
        
    except Exception as e:
        logger.error(f"❌ Erro na inicialização: {e}", exc_info=True)
        sys.exit(1)
    finally:
        if 'mongo_conn' in locals():
            mongo_conn.close()


if __name__ == "__main__":
    main()
