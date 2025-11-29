// MongoDB Initialization Script
// Cria database, collections e índices para o sistema de detecção de veículos clonados

db = db.getSiblingDB('vehicle_monitoring');

print('🚀 Inicializando database: vehicle_monitoring');

// ============================================================================
// COLLECTION: reads (Leituras de placas)
// ============================================================================

db.createCollection('reads', {
    validator: {
        $jsonSchema: {
            bsonType: "object",
            required: ["deviceId", "plate", "location", "timestamp", "analyzed"],
            properties: {
                deviceId: {
                    bsonType: "string",
                    description: "ID do dispositivo (câmera LPR)"
                },
                plate: {
                    bsonType: "string",
                    pattern: "^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$",
                    description: "Placa no formato brasileiro (AAA1234 ou AAA1A23)"
                },
                location: {
                    bsonType: "object",
                    required: ["type", "coordinates"],
                    properties: {
                        type: {
                            enum: ["Point"],
                            description: "Tipo de geometria GeoJSON"
                        },
                        coordinates: {
                            bsonType: "array",
                            minItems: 2,
                            maxItems: 2,
                            description: "Coordenadas [longitude, latitude]"
                        }
                    }
                },
                timestamp: {
                    bsonType: "date",
                    description: "Momento da detecção"
                },
                analyzed: {
                    bsonType: "bool",
                    description: "Flag indicando se detecção já foi analisada pelo Analyzer Service"
                },
                city: {
                    bsonType: "string",
                    description: "Cidade da detecção (obtido via reverse geocoding)"
                },
                state: {
                    bsonType: "string",
                    description: "Estado da detecção"
                }
            }
        }
    }
});

print('✅ Collection "reads" criada');

// Índices para collection reads
db.reads.createIndex(
    { plate: 1, timestamp: -1 },
    { 
        name: "idx_plate_timestamp",
        background: true 
    }
);
print('✅ Índice criado: plate + timestamp (para busca de histórico)');

db.reads.createIndex(
    { location: "2dsphere" },
    { 
        name: "idx_location_2dsphere",
        background: true 
    }
);
print('✅ Índice criado: location 2dsphere (para queries geoespaciais)');

db.reads.createIndex(
    { timestamp: 1 },
    { 
        name: "idx_timestamp_ttl",
        expireAfterSeconds: 7776000,  // 90 dias (90 * 24 * 60 * 60)
        background: true 
    }
);
print('✅ Índice TTL criado: dados expiram após 90 dias');

db.reads.createIndex(
    { deviceId: 1, timestamp: -1 },
    { 
        name: "idx_device_timestamp",
        background: true 
    }
);
print('✅ Índice criado: deviceId + timestamp');

db.reads.createIndex(
    { analyzed: 1, plate: 1 },
    { 
        name: "idx_analyzed_plate",
        background: true 
    }
);
print('✅ Índice criado: analyzed + plate (para Analyzer Service buscar detecções pendentes)');

// ============================================================================
// COLLECTION: alerts (Alertas de clonagem)
// ============================================================================

db.createCollection('alerts', {
    validator: {
        $jsonSchema: {
            bsonType: "object",
            required: ["plate", "severity", "detections", "analysis", "created_at", "status"],
            properties: {
                plate: {
                    bsonType: "string",
                    description: "Placa suspeita de clonagem"
                },
                severity: {
                    enum: ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
                    description: "Nível de severidade do alerta"
                },
                detections: {
                    bsonType: "array",
                    minItems: 2,
                    description: "Par de detecções suspeitas"
                },
                analysis: {
                    bsonType: "object",
                    required: ["distance_km", "time_hours", "required_speed_kmh", "verdict"],
                    description: "Análise geoespacial e temporal"
                },
                created_at: {
                    bsonType: "date",
                    description: "Momento de criação do alerta"
                },
                status: {
                    enum: ["active", "investigating", "resolved", "false_positive"],
                    description: "Status do alerta"
                },
                notes: {
                    bsonType: "string",
                    description: "Observações sobre investigação"
                }
            }
        }
    }
});

print('✅ Collection "alerts" criada');

// Índices para collection alerts
db.alerts.createIndex(
    { plate: 1, created_at: -1 },
    { 
        name: "idx_alert_plate_created",
        background: true 
    }
);
print('✅ Índice criado: plate + created_at');

db.alerts.createIndex(
    { status: 1, created_at: -1 },
    { 
        name: "idx_alert_status",
        background: true 
    }
);
print('✅ Índice criado: status + created_at');

db.alerts.createIndex(
    { severity: 1, created_at: -1 },
    { 
        name: "idx_alert_severity",
        background: true 
    }
);
print('✅ Índice criado: severity + created_at');

db.alerts.createIndex(
    { created_at: -1 },
    { 
        name: "idx_alert_recent",
        background: true 
    }
);
print('✅ Índice criado: created_at (para alertas recentes)');

// ============================================================================
// COLLECTION: stats (Estatísticas agregadas)
// ============================================================================

db.createCollection('stats');
print('✅ Collection "stats" criada');

db.stats.createIndex(
    { date: 1, metric: 1 },
    { 
        name: "idx_stats_date_metric",
        background: true,
        unique: true 
    }
);
print('✅ Índice criado: date + metric');

// ============================================================================
// INSERIR DOCUMENTO DE INICIALIZAÇÃO
// ============================================================================

db.stats.insertOne({
    metric: "system_initialized",
    date: new Date(),
    value: 1,
    metadata: {
        version: "1.0.0",
        initialized_at: new Date(),
        description: "Sistema de Detecção de Veículos Clonados"
    }
});

print('✅ Documento de inicialização inserido');

// ============================================================================
// VERIFICAÇÃO FINAL
// ============================================================================

print('\n📊 RESUMO DA INICIALIZAÇÃO:');
print('   Database: ' + db.getName());
print('   Collections criadas: ' + db.getCollectionNames().length);
print('   - reads: ' + db.reads.getIndexes().length + ' índices');
print('   - alerts: ' + db.alerts.getIndexes().length + ' índices');
print('   - stats: ' + db.stats.getIndexes().length + ' índices');
print('\n✅ Inicialização concluída com sucesso!\n');
