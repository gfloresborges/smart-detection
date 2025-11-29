"""
Configurações para o simulador de câmeras Edge
"""

# Configurações MQTT
MQTT_BROKER = "localhost"
MQTT_PORT = 1883
MQTT_TOPIC = "city/traffic/reads"
MQTT_QOS = 1
MQTT_CLIENT_ID = "edge_camera_simulator"

# Configurações do Simulador
DATA_FILE = "../data/Sample reads.json"
PUBLISH_INTERVAL = 1.0  # DEPRECATED - não usado no modo aleatório
BATCH_SIZE = 1  # quantas mensagens publicar por vez

# Modo de operação
SIMULATE_REALTIME = True  # True = distribui aleatoriamente ao longo do tempo / False = publica todas de uma vez
PUBLISH_WINDOW = 60  # segundos - janela de tempo para distribuir mensagens aleatoriamente (1 minuto)
LOOP_DATASET = False  # True = repete dataset infinitamente / False = para após publicar todas
