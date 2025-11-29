#!/usr/bin/env python3
"""
Clone Analyzer Service - Cloud Layer
=====================================

Microsserviço daemon responsável por:
- Buscar periodicamente placas com múltiplas detecções não analisadas
- Calcular distância geodésica e velocidade entre pares de detecções
- Aplicar regras de negócio para detectar clonagem
- Gerar alertas quando clonagem detectada
- Marcar detecções como analisadas

Regra de Detecção:
    - distance_real = distance_geodesic × 1.3 (margem para rotas não lineares)
    - speed = distance_real / time_hours
    - ALERTA se: speed > 120 km/h AND distance > 500 km

Severity Levels:
    - CRITICAL: > 300 km/h
    - HIGH: 200-300 km/h
    - MEDIUM: 150-200 km/h
    - LOW: 120-150 km/h

Arquitetura:
    - Roda em loop infinito
    - A cada ANALYSIS_INTERVAL segundos, busca detecções pendentes
    - Processa todas as placas com múltiplas detecções
    - Escalável: pode rodar múltiplas instâncias em paralelo
"""

import logging
import sys
import time
from datetime import datetime, timezone
from typing import Dict, List, Tuple

from geopy.distance import geodesic
from pymongo import MongoClient

# ============================================================================
# CONFIGURAÇÃO
# ============================================================================

# MongoDB Configuration
MONGO_HOST = "localhost"
MONGO_PORT = 27017
MONGO_DB = "vehicle_monitoring"

# Analysis Configuration
ANALYSIS_INTERVAL = 5   # segundos entre análises
MIN_DISTANCE_KM = 500   # distância mínima para suspeita (km)
MAX_SPEED_KMH = 120     # velocidade máxima legal (km/h)
ROAD_FACTOR = 1.3       # fator de correção para rotas não lineares

# Severity Thresholds
SEVERITY_THRESHOLDS = {
    "CRITICAL": 300,  # km/h
    "HIGH": 200,
    "MEDIUM": 150,
    "LOW": 120
}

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
        self.alerts = self.db["alerts"]
        logger.info(f"✅ Conectado ao MongoDB: {host}:{port}/{database}")
    
    def get_unanalyzed_plates(self) -> List[str]:
        """
        Busca placas que têm detecções não analisadas.
        
        Returns:
            Lista de todas as placas com detecções pendentes
        """
        pipeline = [
            {"$match": {"analyzed": False}},
            {"$group": {
                "_id": "$plate",
                "count": {"$sum": 1}
            }},
            {"$sort": {"count": -1}}
        ]
        
        result = list(self.reads.aggregate(pipeline))
        plates = [r["_id"] for r in result]
        
        if plates:
            logger.info(f"🔍 Encontradas {len(plates)} placas com detecções pendentes")
        
        return plates
    
    def get_plate_detections(self, plate: str, analyzed: bool = False) -> List[Dict]:
        """
        Busca todas as detecções de uma placa.
        
        Args:
            plate: Placa do veículo
            analyzed: Se True, busca apenas analisadas; se False, apenas não analisadas
            
        Returns:
            Lista de detecções ordenadas por timestamp
        """
        detections = list(self.reads.find(
            {"plate": plate, "analyzed": analyzed},
            sort=[("timestamp", 1)]
        ))
        
        # Normalizar timestamps para timezone-aware
        for d in detections:
            if d["timestamp"].tzinfo is None:
                d["timestamp"] = d["timestamp"].replace(tzinfo=timezone.utc)
        
        return detections
    
    def mark_as_analyzed(self, detection_ids: List):
        """
        Marca detecções como analisadas.
        
        Args:
            detection_ids: Lista de ObjectIds das detecções
        """
        result = self.reads.update_many(
            {"_id": {"$in": detection_ids}},
            {"$set": {"analyzed": True}}
        )
        logger.debug(f"✅ Marcadas {result.modified_count} detecções como analisadas")
    
    def insert_alert(self, alert: Dict):
        """
        Insere alerta no MongoDB.
        
        Args:
            alert: Dados do alerta
        """
        self.alerts.insert_one(alert)
        logger.info(f"🚨 Alerta criado: {alert['plate']} - {alert['severity']}")

# ============================================================================
# CLONE ANALYZER
# ============================================================================

class CloneAnalyzer:
    """Analisador de clonagem de placas"""
    
    def __init__(self, mongo: MongoDBConnection):
        self.mongo = mongo
        self.alerts_created = 0
    
    def calculate_severity(self, speed_kmh: float) -> str:
        """Calcula nível de severidade baseado na velocidade"""
        if speed_kmh >= SEVERITY_THRESHOLDS["CRITICAL"]:
            return "CRITICAL"
        elif speed_kmh >= SEVERITY_THRESHOLDS["HIGH"]:
            return "HIGH"
        elif speed_kmh >= SEVERITY_THRESHOLDS["MEDIUM"]:
            return "MEDIUM"
        else:
            return "LOW"
    
    def analyze_pair(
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
        # Extrair coordenadas (GeoJSON: [lon, lat] -> geopy: (lat, lon))
        coords1 = tuple(detection1["location"]["coordinates"][::-1])
        coords2 = tuple(detection2["location"]["coordinates"][::-1])
        
        # Calcular distância geodésica
        distance_geodesic = geodesic(coords1, coords2).kilometers
        
        # Aplicar fator de correção para rotas reais
        distance_real = distance_geodesic * ROAD_FACTOR
        
        # Calcular tempo decorrido
        time_delta = detection2["timestamp"] - detection1["timestamp"]
        time_hours = time_delta.total_seconds() / 3600
        
        # Evitar divisão por zero ou tempo negativo (ordem invertida)
        if abs(time_hours) < 0.001:  # < 3.6 segundos
            return distance_real, time_hours, 0.0, False
        
        # Usar valor absoluto para cálculo de velocidade (independente da ordem)
        time_hours_abs = abs(time_hours)
        
        # Usar valor absoluto para cálculo de velocidade (independente da ordem)
        time_hours_abs = abs(time_hours)
        
        # Calcular velocidade necessária
        speed_kmh = distance_real / time_hours_abs
        
        # Aplicar regra de detecção
        is_cloned = (speed_kmh > MAX_SPEED_KMH) and (distance_real > MIN_DISTANCE_KM)
        
        logger.info(
            f"📏 Análise {detection1['plate']}: {distance_real:.1f}km em {time_hours_abs:.2f}h = "
            f"{speed_kmh:.1f}km/h {'🚨 CLONADA' if is_cloned else '✅ Normal'}"
        )
        
        return distance_real, time_hours, speed_kmh, is_cloned
    
    def create_alert(
        self,
        plate: str,
        detections: List[Dict],
        distance_km: float,
        time_hours: float,
        speed_kmh: float
    ):
        """
        Cria alerta de clonagem.
        
        Args:
            plate: Placa do veículo
            detections: Lista de detecções envolvidas
            distance_km: Distância calculada
            time_hours: Tempo decorrido
            speed_kmh: Velocidade calculada
        """
        severity = self.calculate_severity(speed_kmh)
        
        alert = {
            "plate": plate,
            "severity": severity,
            "created_at": datetime.utcnow(),
            "status": "active",  # Alterado de PENDING para active
            "detections": [
                {
                    "deviceId": d["deviceId"],
                    "timestamp": d["timestamp"],
                    "location": d["location"]
                }
                for d in detections
            ],
            "analysis": {
                "distance_km": round(distance_km, 2),
                "time_hours": round(time_hours, 2),
                "required_speed_kmh": round(speed_kmh, 2),  # Alterado de speed_kmh
                "verdict": "CLONED",  # Adicionado campo obrigatório
                "road_factor": ROAD_FACTOR,
                "threshold_speed": MAX_SPEED_KMH,
                "threshold_distance": MIN_DISTANCE_KM
            }
        }
        
        self.mongo.insert_alert(alert)
        self.alerts_created += 1
    
    def analyze_plate(self, plate: str):
        """
        Analisa todas as detecções de uma placa (analisadas + não analisadas).
        Busca padrões de clonagem comparando TODAS as leituras da placa.
        
        Args:
            plate: Placa do veículo
        """
        # Buscar TODAS as detecções da placa (não só as pendentes)
        all_detections = list(self.mongo.reads.find(
            {"plate": plate},
            sort=[("timestamp", 1)]
        ))
        
        # Normalizar timestamps
        for d in all_detections:
            if d["timestamp"].tzinfo is None:
                d["timestamp"] = d["timestamp"].replace(tzinfo=timezone.utc)
        
        # Buscar apenas as não analisadas (para marcar depois)
        unanalyzed = [d for d in all_detections if not d.get("analyzed", False)]
        
        if len(unanalyzed) < 1:
            logger.debug(f"ℹ️  Placa {plate}: nenhuma detecção pendente")
            return
        
        # Coletar IDs das não analisadas para marcar depois
        unanalyzed_ids = [d["_id"] for d in unanalyzed]
        
        # Se tem menos de 2 detecções no total, não pode comparar
        if len(all_detections) < 2:
            logger.debug(f"ℹ️  Placa {plate}: única detecção (sem par para comparar)")
            self.mongo.mark_as_analyzed(unanalyzed_ids)
            return
        
        # Analisar TODOS os pares consecutivos (mesmo as já analisadas)
        logger.info(f"🔍 Analisando placa {plate}: {len(all_detections)} detecções totais, {len(unanalyzed)} novas")
        
        for i in range(len(all_detections) - 1):
            detection1 = all_detections[i]
            detection2 = all_detections[i + 1]
            
            distance_km, time_hours, speed_kmh, is_cloned = self.analyze_pair(
                detection1, detection2
            )
            
            # Se detectou clonagem, criar alerta
            if is_cloned:
                self.create_alert(
                    plate,
                    [detection1, detection2],
                    distance_km,
                    time_hours,
                    speed_kmh
                )
        
        # Marcar apenas as novas como analisadas
        self.mongo.mark_as_analyzed(unanalyzed_ids)
    
    def run_analysis_cycle(self):
        """
        Executa um ciclo completo de análise.
        Busca todas as placas pendentes e analisa.
        """
        logger.info("🔄 Iniciando ciclo de análise...")
        
        # Buscar placas com detecções pendentes
        plates = self.mongo.get_unanalyzed_plates()
        
        if not plates:
            logger.info("✅ Nenhuma placa pendente para análise")
            return
        
        # Analisar cada placa
        for plate in plates:
            try:
                self.analyze_plate(plate)
            except Exception as e:
                logger.error(f"❌ Erro ao analisar placa {plate}: {e}")
        
        logger.info(f"✅ Ciclo concluído. Alertas criados neste ciclo: {self.alerts_created}")
        self.alerts_created = 0  # Reset para próximo ciclo

# ============================================================================
# DAEMON
# ============================================================================

class AnalyzerDaemon:
    """Daemon que executa análises periodicamente"""
    
    def __init__(self, analyzer: CloneAnalyzer, interval: int):
        self.analyzer = analyzer
        self.interval = interval
        self.running = False
    
    def start(self):
        """Inicia o daemon"""
        logger.info("🚀 Iniciando Clone Analyzer Service (Cloud Layer)...")
        logger.info(f"📍 MongoDB: {MONGO_HOST}:{MONGO_PORT}/{MONGO_DB}")
        logger.info(f"📍 Intervalo de análise: {self.interval} segundos")
        logger.info(f"📍 Regras: distance > {MIN_DISTANCE_KM}km, speed > {MAX_SPEED_KMH}km/h")
        
        self.running = True
        
        while self.running:
            try:
                self.analyzer.run_analysis_cycle()
                logger.info(f"⏰ Aguardando {self.interval} segundos até próxima análise...\n")
                time.sleep(self.interval)
                
            except KeyboardInterrupt:
                logger.info("\n🛑 Daemon interrompido pelo usuário")
                self.running = False
            except Exception as e:
                logger.error(f"❌ Erro no ciclo de análise: {e}")
                time.sleep(self.interval)
    
    def stop(self):
        """Para o daemon"""
        self.running = False

# ============================================================================
# MAIN
# ============================================================================

def main():
    """Ponto de entrada do serviço"""
    try:
        # Conectar ao MongoDB
        mongo = MongoDBConnection(MONGO_HOST, MONGO_PORT, MONGO_DB)
        
        # Criar analyzer
        analyzer = CloneAnalyzer(mongo)
        
        # Criar e iniciar daemon
        daemon = AnalyzerDaemon(analyzer, ANALYSIS_INTERVAL)
        daemon.start()
        
    except KeyboardInterrupt:
        logger.info("\n🛑 Serviço interrompido pelo usuário")
    except Exception as e:
        logger.error(f"❌ Erro fatal: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
