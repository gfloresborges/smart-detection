#!/usr/bin/env python3
"""
API REST Service
Fornece endpoints HTTP para consulta de alertas e leituras.

Endpoints:
    GET /alerts - Lista todos os alertas
    GET /alerts/{plate} - Alertas de uma placa específica
    GET /alerts/stats - Estatísticas de alertas
    GET /reads - Lista todas as leituras
    GET /reads/{plate} - Leituras de uma placa
    GET /reads/stats - Estatísticas de leituras
    GET /health - Status do sistema
"""

import os
import logging
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure

# ============================================================================
# CONFIGURAÇÕES
# ============================================================================

# MongoDB
MONGO_HOST = os.getenv("MONGO_HOST", "localhost")
MONGO_PORT = int(os.getenv("MONGO_PORT", "27017"))
MONGO_DB = os.getenv("MONGO_DB", "vehicle_monitoring")

# API
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8000"))

# Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============================================================================
# MODELOS PYDANTIC
# ============================================================================

class Location(BaseModel):
    """Localização GeoJSON"""
    type: str = "Point"
    coordinates: List[float] = Field(..., description="[longitude, latitude]")

class Detection(BaseModel):
    """Detecção individual"""
    deviceId: str
    timestamp: datetime
    location: Location

class Analysis(BaseModel):
    """Análise de clonagem"""
    distance_km: float
    time_hours: float
    required_speed_kmh: float
    verdict: str
    road_factor: float
    threshold_speed: float
    threshold_distance: float

class Alert(BaseModel):
    """Alerta de clonagem"""
    id: str = Field(alias="_id")
    plate: str
    severity: str
    created_at: datetime
    status: str
    detections: List[Detection]
    analysis: Analysis

    class Config:
        populate_by_name = True

class Read(BaseModel):
    """Leitura de placa"""
    id: str = Field(alias="_id")
    deviceId: str
    plate: str
    timestamp: datetime
    location: Location
    analyzed: bool

    class Config:
        populate_by_name = True

class AlertStats(BaseModel):
    """Estatísticas de alertas"""
    total: int
    by_severity: Dict[str, int]
    by_status: Dict[str, int]
    top_plates: List[Dict[str, Any]]

class ReadStats(BaseModel):
    """Estatísticas de leituras"""
    total: int
    analyzed: int
    pending: int
    unique_plates: int
    unique_devices: int

class HealthResponse(BaseModel):
    """Status de saúde do sistema"""
    status: str
    timestamp: datetime
    services: Dict[str, str]

# ============================================================================
# CONEXÃO MONGODB
# ============================================================================

class MongoDB:
    """Gerencia conexão com MongoDB"""
    
    def __init__(self, host: str, port: int, db_name: str):
        self.host = host
        self.port = port
        self.db_name = db_name
        self.client = None
        self.db = None
        self.reads = None
        self.alerts = None
        
    def connect(self):
        """Conecta ao MongoDB"""
        try:
            self.client = MongoClient(
                self.host,
                self.port,
                serverSelectionTimeoutMS=5000
            )
            # Testa conexão
            self.client.admin.command('ping')
            
            self.db = self.client[self.db_name]
            self.reads = self.db.reads
            self.alerts = self.db.alerts
            
            logger.info(f"✅ Conectado ao MongoDB: {self.host}:{self.port}/{self.db_name}")
            return True
            
        except ConnectionFailure as e:
            logger.error(f"❌ Erro ao conectar ao MongoDB: {e}")
            return False
    
    def is_connected(self) -> bool:
        """Verifica se está conectado"""
        try:
            if self.client:
                self.client.admin.command('ping')
                return True
        except:
            pass
        return False

# ============================================================================
# FASTAPI APP
# ============================================================================

app = FastAPI(
    title="Vehicle Clone Detection API",
    description="API REST para consulta de alertas e leituras de veículos clonados",
    version="1.0.0"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Conexão MongoDB global
mongo = MongoDB(MONGO_HOST, MONGO_PORT, MONGO_DB)

# ============================================================================
# EVENTOS
# ============================================================================

@app.on_event("startup")
async def startup_event():
    """Inicialização da API"""
    logger.info("🚀 Iniciando API REST Service...")
    logger.info(f"📍 MongoDB: {MONGO_HOST}:{MONGO_PORT}/{MONGO_DB}")
    logger.info(f"📍 API: {API_HOST}:{API_PORT}")
    
    if not mongo.connect():
        logger.error("❌ Falha ao conectar ao MongoDB")

@app.on_event("shutdown")
async def shutdown_event():
    """Encerramento da API"""
    logger.info("🛑 Encerrando API REST Service...")
    if mongo.client:
        mongo.client.close()

# ============================================================================
# ENDPOINTS - HEALTH
# ============================================================================

@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Verifica status do sistema"""
    mongodb_status = "healthy" if mongo.is_connected() else "unhealthy"
    
    overall_status = "healthy" if mongodb_status == "healthy" else "unhealthy"
    
    return {
        "status": overall_status,
        "timestamp": datetime.now(timezone.utc),
        "services": {
            "mongodb": mongodb_status,
            "api": "healthy"
        }
    }

# ============================================================================
# ENDPOINTS - ALERTS
# ============================================================================

@app.get("/alerts", response_model=List[Alert])
async def get_alerts(
    limit: int = Query(100, ge=1, le=1000),
    skip: int = Query(0, ge=0),
    severity: Optional[str] = None,
    status: Optional[str] = None
):
    """Lista todos os alertas com paginação e filtros"""
    if not mongo.is_connected():
        raise HTTPException(status_code=503, detail="MongoDB não disponível")
    
    # Construir filtro
    filter_query = {}
    if severity:
        filter_query["severity"] = severity
    if status:
        filter_query["status"] = status
    
    # Buscar alertas
    alerts = list(mongo.alerts.find(filter_query).skip(skip).limit(limit).sort("created_at", -1))
    
    # Converter ObjectId para string
    for alert in alerts:
        alert["_id"] = str(alert["_id"])
    
    return alerts

@app.get("/alerts/stats", response_model=AlertStats)
async def get_alerts_stats():
    """Retorna estatísticas de alertas"""
    if not mongo.is_connected():
        raise HTTPException(status_code=503, detail="MongoDB não disponível")
    
    # Total de alertas
    total = mongo.alerts.count_documents({})
    
    # Por severidade
    severity_pipeline = [
        {"$group": {"_id": "$severity", "count": {"$sum": 1}}}
    ]
    by_severity = {item["_id"]: item["count"] for item in mongo.alerts.aggregate(severity_pipeline)}
    
    # Por status
    status_pipeline = [
        {"$group": {"_id": "$status", "count": {"$sum": 1}}}
    ]
    by_status = {item["_id"]: item["count"] for item in mongo.alerts.aggregate(status_pipeline)}
    
    # Top placas
    top_plates_pipeline = [
        {"$group": {"_id": "$plate", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 10}
    ]
    top_plates = [
        {"plate": item["_id"], "alerts": item["count"]}
        for item in mongo.alerts.aggregate(top_plates_pipeline)
    ]
    
    return {
        "total": total,
        "by_severity": by_severity,
        "by_status": by_status,
        "top_plates": top_plates
    }

@app.get("/alerts/{plate}", response_model=List[Alert])
async def get_alerts_by_plate(plate: str):
    """Busca alertas de uma placa específica"""
    if not mongo.is_connected():
        raise HTTPException(status_code=503, detail="MongoDB não disponível")
    
    alerts = list(mongo.alerts.find({"plate": plate.upper()}).sort("created_at", -1))
    
    if not alerts:
        raise HTTPException(status_code=404, detail=f"Nenhum alerta encontrado para placa {plate}")
    
    # Converter ObjectId para string
    for alert in alerts:
        alert["_id"] = str(alert["_id"])
    
    return alerts

# ============================================================================
# ENDPOINTS - READS
# ============================================================================

@app.get("/reads", response_model=List[Read])
async def get_reads(
    limit: int = Query(100, ge=1, le=1000),
    skip: int = Query(0, ge=0),
    plate: Optional[str] = None,
    analyzed: Optional[bool] = None
):
    """Lista todas as leituras com paginação e filtros"""
    if not mongo.is_connected():
        raise HTTPException(status_code=503, detail="MongoDB não disponível")
    
    # Construir filtro
    filter_query = {}
    if plate:
        filter_query["plate"] = plate.upper()
    if analyzed is not None:
        filter_query["analyzed"] = analyzed
    
    # Buscar leituras
    reads = list(mongo.reads.find(filter_query).skip(skip).limit(limit).sort("timestamp", -1))
    
    # Converter ObjectId para string
    for read in reads:
        read["_id"] = str(read["_id"])
    
    return reads

@app.get("/reads/stats", response_model=ReadStats)
async def get_reads_stats():
    """Retorna estatísticas de leituras"""
    if not mongo.is_connected():
        raise HTTPException(status_code=503, detail="MongoDB não disponível")
    
    # Total de leituras
    total = mongo.reads.count_documents({})
    
    # Analisadas
    analyzed = mongo.reads.count_documents({"analyzed": True})
    
    # Pendentes
    pending = mongo.reads.count_documents({"analyzed": False})
    
    # Placas únicas
    unique_plates = len(mongo.reads.distinct("plate"))
    
    # Dispositivos únicos
    unique_devices = len(mongo.reads.distinct("deviceId"))
    
    return {
        "total": total,
        "analyzed": analyzed,
        "pending": pending,
        "unique_plates": unique_plates,
        "unique_devices": unique_devices
    }

@app.get("/reads/{plate}", response_model=List[Read])
async def get_reads_by_plate(plate: str):
    """Busca leituras de uma placa específica"""
    if not mongo.is_connected():
        raise HTTPException(status_code=503, detail="MongoDB não disponível")
    
    reads = list(mongo.reads.find({"plate": plate.upper()}).sort("timestamp", -1))
    
    if not reads:
        raise HTTPException(status_code=404, detail=f"Nenhuma leitura encontrada para placa {plate}")
    
    # Converter ObjectId para string
    for read in reads:
        read["_id"] = str(read["_id"])
    
    return reads

# ============================================================================
# MAIN
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=API_HOST, port=API_PORT)
