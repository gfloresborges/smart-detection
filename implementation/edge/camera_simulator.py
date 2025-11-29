#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Simulador de Câmeras LPR (License Plate Recognition)
Simula múltiplas câmeras distribuídas publicando leituras via MQTT
"""

import json
import time
import os
import sys
import random
from datetime import datetime
from pathlib import Path

try:
    import paho.mqtt.client as mqtt
except ImportError:
    print("❌ Biblioteca paho-mqtt não encontrada!")
    print("📦 Instalando paho-mqtt...")
    os.system(f"{sys.executable} -m pip install paho-mqtt")
    import paho.mqtt.client as mqtt

import config


class CameraSimulator:
    """Simula câmeras LPR distribuídas geograficamente"""
    
    def __init__(self):
        self.client = None
        self.reads_data = []
        self.published_count = 0
        self.connected = False
        
    def on_connect(self, client, userdata, flags, rc):
        """Callback chamado quando conecta ao broker MQTT"""
        if rc == 0:
            self.connected = True
            print(f"✅ Conectado ao broker MQTT em {config.MQTT_BROKER}:{config.MQTT_PORT}")
            print(f"📡 Tópico: {config.MQTT_TOPIC}")
            print(f"🔧 QoS: {config.MQTT_QOS}")
        else:
            print(f"❌ Falha na conexão. Código: {rc}")
            error_messages = {
                1: "Versão de protocolo incorreta",
                2: "Identificador de cliente inválido",
                3: "Servidor indisponível",
                4: "Usuário ou senha inválidos",
                5: "Não autorizado"
            }
            print(f"   Motivo: {error_messages.get(rc, 'Erro desconhecido')}")
    
    def on_publish(self, client, userdata, mid):
        """Callback chamado quando mensagem é publicada"""
        self.published_count += 1
    
    def on_disconnect(self, client, userdata, rc):
        """Callback chamado quando desconecta do broker"""
        self.connected = False
        if rc != 0:
            print(f"⚠️  Desconexão inesperada. Código: {rc}")
    
    def load_data(self):
        """Carrega dados do arquivo JSON"""
        data_path = Path(__file__).parent / config.DATA_FILE
        
        if not data_path.exists():
            print(f"❌ Arquivo de dados não encontrado: {data_path}")
            return False
        
        try:
            with open(data_path, 'r', encoding='utf-8') as f:
                self.reads_data = json.load(f)
            
            print(f"📊 Dataset carregado: {len(self.reads_data)} leituras")
            
            # Estatísticas do dataset
            devices = set(r['deviceId'] for r in self.reads_data)
            plates = set(r['plate'] for r in self.reads_data)
            
            print(f"   📷 Câmeras simuladas: {len(devices)}")
            print(f"   🚗 Placas únicas: {len(plates)}")
            
            return True
            
        except json.JSONDecodeError as e:
            print(f"❌ Erro ao decodificar JSON: {e}")
            return False
        except Exception as e:
            print(f"❌ Erro ao carregar dados: {e}")
            return False
    
    def connect_mqtt(self):
        """Conecta ao broker MQTT"""
        try:
            self.client = mqtt.Client(client_id=config.MQTT_CLIENT_ID)
            self.client.on_connect = self.on_connect
            self.client.on_publish = self.on_publish
            self.client.on_disconnect = self.on_disconnect
            
            print(f"🔌 Conectando ao broker MQTT...")
            print(f"   Host: {config.MQTT_BROKER}")
            print(f"   Port: {config.MQTT_PORT}")
            
            self.client.connect(config.MQTT_BROKER, config.MQTT_PORT, 60)
            self.client.loop_start()
            
            # Aguarda conexão
            timeout = 5
            start_time = time.time()
            while not self.connected and (time.time() - start_time) < timeout:
                time.sleep(0.1)
            
            if not self.connected:
                print("❌ Timeout na conexão com broker MQTT")
                print("⚠️  Certifique-se que o Mosquitto está rodando:")
                print("   → docker-compose up -d mosquitto")
                print("   → brew services start mosquitto")
                return False
            
            return True
            
        except Exception as e:
            print(f"❌ Erro ao conectar ao MQTT: {e}")
            return False
    
    def publish_reading(self, reading):
        """Publica uma leitura no tópico MQTT"""
        try:
            # Normalizar deviceId para string
            normalized_reading = reading.copy()
            normalized_reading['deviceId'] = str(normalized_reading['deviceId'])
            
            # Criar payload JSON
            payload = json.dumps(normalized_reading, ensure_ascii=False)
            
            # Publicar mensagem
            result = self.client.publish(
                config.MQTT_TOPIC,
                payload,
                qos=config.MQTT_QOS
            )
            
            # Verificar se publicação foi aceita
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                return True
            else:
                print(f"⚠️  Erro ao publicar: {result.rc}")
                return False
                
        except Exception as e:
            print(f"❌ Erro ao publicar leitura: {e}")
            return False
    
    def display_reading(self, reading, index, total):
        """Exibe informações da leitura publicada"""
        device = reading['deviceId']
        plate = reading['plate']
        timestamp = reading['timestamp']
        lat = reading['latitude']
        lon = reading['longitude']
        
        print(f"📤 [{index}/{total}] "
              f"Device: {device} | "
              f"Placa: {plate} | "
              f"GPS: ({lat:.4f}, {lon:.4f}) | "
              f"Time: {timestamp}")
    
    def run(self):
        """Executa o simulador"""
        print("\n" + "="*80)
        print("🎬 SIMULADOR DE CÂMERAS LPR - CAMADA EDGE")
        print("="*80 + "\n")
        
        # Carregar dados
        if not self.load_data():
            return
        
        print()
        
        # Conectar ao MQTT
        if not self.connect_mqtt():
            return
        
        print()
        
        # Publicar leituras
        total = len(self.reads_data)
        
        if config.SIMULATE_REALTIME:
            print(f"⏱️  Modo: Distribuição Aleatória ao longo de {config.PUBLISH_WINDOW}s")
        else:
            print(f"⚡ Modo: Rápido (todas de uma vez)")
        
        print(f"🚀 Iniciando publicação de {total} leituras...\n")
        
        try:
            while True:
                if config.SIMULATE_REALTIME:
                    # Criar timestamps aleatórios distribuídos ao longo da janela de tempo
                    window_seconds = config.PUBLISH_WINDOW
                    timestamps = sorted([random.uniform(0, window_seconds) for _ in range(total)])
                    
                    start_time = time.time()
                    
                    for idx, (reading, target_time) in enumerate(zip(self.reads_data, timestamps), 1):
                        # Calcular quanto tempo esperar até o próximo envio
                        elapsed = time.time() - start_time
                        wait_time = target_time - elapsed
                        
                        if wait_time > 0:
                            time.sleep(wait_time)
                        
                        # Publicar leitura
                        if self.publish_reading(reading):
                            self.display_reading(reading, idx, total)
                else:
                    # Modo rápido - publicar todas de uma vez
                    for idx, reading in enumerate(self.reads_data, 1):
                        if self.publish_reading(reading):
                            self.display_reading(reading, idx, total)
                
                # Verificar se deve repetir
                if not config.LOOP_DATASET:
                    break
                
                print(f"\n🔄 Reiniciando dataset (loop ativado)...\n")
        
        except KeyboardInterrupt:
            print("\n\n⏸️  Simulação interrompida pelo usuário")
        
        finally:
            # Estatísticas finais
            print("\n" + "-"*80)
            print(f"📊 ESTATÍSTICAS FINAIS")
            print("-"*80)
            print(f"   Total de leituras publicadas: {self.published_count}")
            print(f"   Dataset completo: {total} leituras")
            print(f"   Taxa de sucesso: {(self.published_count/total)*100:.1f}%")
            print()
            
            # Desconectar
            print("🔌 Desconectando do broker MQTT...")
            self.client.loop_stop()
            self.client.disconnect()
            print("✅ Simulador encerrado com sucesso!\n")


def main():
    """Função principal"""
    simulator = CameraSimulator()
    simulator.run()


if __name__ == "__main__":
    main()
