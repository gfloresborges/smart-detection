#!/usr/bin/env python3
"""
MQTT Consumer Service - Fog Layer
==================================

Microsserviço responsável por:
- Consumir mensagens MQTT do topic "city/traffic/reads"
- Validar e normalizar dados
- Persistir leituras no MongoDB

Este serviço NÃO faz análise de clonagem.
A análise é feita pelo Analyzer Service (Cloud Layer).
"""

import json
import logging
import sys
from datetime import datetime
from typing import Dict

import paho.mqtt.client as mqtt
from pymongo import MongoClient

# ============================================================================
# CONFIGURAÇÃO
# ============================================================================

# MQTT Configuration
MQTT_BROKER = "localhost"
MQTT_PORT = 1883
MQTT_TOPIC = "city/traffic/reads"
MQTT_CLIENT_ID = "mqtt_consumer_service"
MQTT_QOS = 1

# MongoDB Configuration
MONGO_HOST = "localhost"
MONGO_PORT = 27017
MONGO_DB = "vehicle_monitoring"

# Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============================================================================
# MONGODB CONNECTION
# ============================================================================

class MongoDBConnection:
    """Gerencia conexão com MongoDB"""
    
    def __init__(self, host: str, port: int, database: str):
        self.client = MongoClient(host, port)
        self.db = self.client[database]
        self.reads = self.db["reads"]
        logger.info(f"✅ Conectado ao MongoDB: {host}:{port}/{database}")
    
    def insert_reading(self, reading: Dict) -> bool:
        """
        Insere leitura no MongoDB.
        
        Args:
            reading: Dados da leitura
            
        Returns:
            True se inserção bem-sucedida
        """
        try:
            # Adicionar flag de não analisado
            reading["analyzed"] = False
            self.reads.insert_one(reading)
            return True
        except Exception as e:
            logger.error(f"❌ Erro ao inserir leitura: {e}")
            return False

# ============================================================================
# MQTT CONSUMER
# ============================================================================

class MQTTConsumer:
    """Consome mensagens MQTT e persiste no MongoDB"""
    
    def __init__(self, mongo: MongoDBConnection):
        self.mongo = mongo
        self.client = mqtt.Client(client_id=MQTT_CLIENT_ID)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect
        self.processed_count = 0
    
    def on_connect(self, client, userdata, flags, rc):
        """Callback quando conecta ao broker MQTT"""
        if rc == 0:
            logger.info(f"✅ Conectado ao broker MQTT: {MQTT_BROKER}:{MQTT_PORT}")
            client.subscribe(MQTT_TOPIC, qos=MQTT_QOS)
            logger.info(f"📡 Inscrito no topic: {MQTT_TOPIC} (QoS {MQTT_QOS})")
        else:
            logger.error(f"❌ Falha na conexão MQTT. Código: {rc}")
    
    def on_disconnect(self, client, userdata, rc):
        """Callback quando desconecta do broker"""
        if rc != 0:
            logger.warning(f"⚠️  Desconectado do broker MQTT. Código: {rc}")
        else:
            logger.info("📴 Desconectado do broker MQTT (normal)")
    
    def on_message(self, client, userdata, msg):
        """
        Callback quando recebe mensagem MQTT.
        Processa e salva no MongoDB.
        """
        try:
            # Parse JSON
            reading = json.loads(msg.payload.decode())
            plate = reading.get("plate", "UNKNOWN")
            
            self.processed_count += 1
            logger.info(f"📨 Mensagem recebida #{self.processed_count}: {plate}")
            
            # Processar e salvar
            self.process_reading(reading)
            
        except json.JSONDecodeError as e:
            logger.error(f"❌ Erro ao decodificar JSON: {e}")
        except Exception as e:
            logger.error(f"❌ Erro ao processar mensagem: {e}")
    
    def process_reading(self, reading: Dict):
        """
        Processa leitura: valida, normaliza e salva.
        
        Args:
            reading: Dados da leitura (deviceId, plate, latitude, longitude, timestamp)
        """
        plate = reading["plate"]
        
        # Converter timestamp string para datetime
        if isinstance(reading["timestamp"], str):
            reading["timestamp"] = datetime.fromisoformat(
                reading["timestamp"].replace('Z', '+00:00')
            )
        
        # Converter latitude/longitude para location formato GeoJSON
        if "latitude" in reading and "longitude" in reading:
            lat = reading["latitude"]
            lon = reading["longitude"]
            reading["location"] = {
                "type": "Point",
                "coordinates": [lon, lat]  # GeoJSON: [longitude, latitude]
            }
            del reading["latitude"]
            del reading["longitude"]
        
        # Salvar no MongoDB
        if self.mongo.insert_reading(reading):
            logger.info(f"💾 Leitura salva: {plate}")
        else:
            logger.error(f"❌ Falha ao salvar: {plate}")
    
    def start(self):
        """Inicia o consumer MQTT"""
        logger.info("🚀 Iniciando MQTT Consumer Service (Fog Layer)...")
        logger.info(f"📍 Broker: {MQTT_BROKER}:{MQTT_PORT}")
        logger.info(f"📍 Topic: {MQTT_TOPIC}")
        logger.info(f"📍 MongoDB: {MONGO_HOST}:{MONGO_PORT}/{MONGO_DB}")
        
        self.client.connect(MQTT_BROKER, MQTT_PORT, 60)
        self.client.loop_forever()

# ============================================================================
# MAIN
# ============================================================================

def main():
    """Ponto de entrada do serviço"""
    try:
        # Conectar ao MongoDB
        mongo = MongoDBConnection(MONGO_HOST, MONGO_PORT, MONGO_DB)
        
        # Iniciar consumer
        consumer = MQTTConsumer(mongo)
        consumer.start()
        
    except KeyboardInterrupt:
        logger.info("\n🛑 Serviço interrompido pelo usuário")
    except Exception as e:
        logger.error(f"❌ Erro fatal: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
