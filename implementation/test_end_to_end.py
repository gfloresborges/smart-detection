#!/usr/bin/env python3
"""
Script de Teste End-to-End - Fase 3
Executa teste completo do sistema de detecção de clonagem
"""

import subprocess
import time
import sys
import os
from pathlib import Path

def run_command(cmd, description):
    """Executa comando e exibe resultado"""
    print(f"\n{'='*70}")
    print(f"🔧 {description}")
    print(f"{'='*70}")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode == 0:
        print(f"✅ Sucesso")
        if result.stdout.strip():
            print(result.stdout)
        return True
    else:
        print(f"❌ Erro (code {result.returncode})")
        if result.stderr.strip():
            print(result.stderr)
        return False

def check_docker():
    """Verifica se Docker está rodando"""
    return run_command(
        "docker ps > /dev/null 2>&1",
        "Verificando Docker Desktop"
    )

def check_containers():
    """Verifica se containers estão rodando"""
    return run_command(
        "docker ps --format '{{.Names}}' | grep -E '(iot-mosquitto|iot-mongodb)'",
        "Verificando containers (Mosquitto + MongoDB)"
    )

def clean_database():
    """Limpa collections do MongoDB"""
    return run_command(
        "docker exec iot-mongodb mongosh vehicle_monitoring --quiet --eval \"db.reads.deleteMany({}); db.alerts.deleteMany({}); print('Banco limpo!')\"",
        "Limpando banco de dados"
    )

def start_consumer_service():
    """Inicia MQTT Consumer Service (Fog Layer) em background"""
    fog_dir = Path(__file__).parent / "fog"
    
    print(f"\n{'='*70}")
    print(f"🔧 Iniciando MQTT Consumer Service (Fog Layer)")
    print(f"{'='*70}")
    print(f"⏳ Iniciando serviço...", end='', flush=True)
    
    # Criar script temporário para iniciar em background
    script = f"""#!/bin/bash
cd '{fog_dir}'
python3 mqtt_consumer_service.py > /tmp/consumer.log 2>&1 &
echo $!
"""
    script_path = "/tmp/start_consumer.sh"
    with open(script_path, 'w') as f:
        f.write(script)
    os.chmod(script_path, 0o755)
    
    # Executar script
    result = subprocess.run(script_path, capture_output=True, text=True, timeout=3)
    
    if result.stdout.strip():
        pid = result.stdout.strip()
        
        # Verificar se processo está rodando
        check = subprocess.run(f"ps -p {pid}", shell=True, capture_output=True)
        if check.returncode == 0:
            print(f" ✅ (PID: {pid})")
            return True
    
    print(f" ❌")
    return False

def start_analyzer_service():
    """Inicia Analyzer Service (Cloud Layer) em background"""
    cloud_dir = Path(__file__).parent / "cloud"
    
    print(f"\n{'='*70}")
    print(f"🔧 Iniciando Analyzer Service (Cloud Layer)")
    print(f"{'='*70}")
    print(f"⏳ Iniciando serviço...", end='', flush=True)
    
    # Criar script temporário para iniciar em background
    script = f"""#!/bin/bash
cd '{cloud_dir}'
python3 analyzer_service.py > /tmp/analyzer.log 2>&1 &
echo $!
"""
    script_path = "/tmp/start_analyzer.sh"
    with open(script_path, 'w') as f:
        f.write(script)
    os.chmod(script_path, 0o755)
    
    # Executar script
    result = subprocess.run(script_path, capture_output=True, text=True, timeout=3)
    
    if result.stdout.strip():
        pid = result.stdout.strip()
        
        # Verificar se processo está rodando
        check = subprocess.run(f"ps -p {pid}", shell=True, capture_output=True)
        if check.returncode == 0:
            print(f" ✅ (PID: {pid})")
            return True
    
    print(f" ❌")
    return False

def run_camera_simulator():
    """Inicia camera simulator em background"""
    edge_dir = Path(__file__).parent / "edge"
    
    print(f"\n{'='*70}")
    print(f"🔧 Iniciando Camera Simulator (308 leituras - distribuição aleatória)")
    print(f"⏱️  Tempo estimado: ~60 segundos")
    print(f"{'='*70}")
    print(f"⏳ Iniciando publicação...", end='', flush=True)
    
    # Iniciar em background
    script = f"""#!/bin/bash
cd '{edge_dir}'
python3 camera_simulator.py > /tmp/simulator.log 2>&1 &
echo $!
"""
    script_path = "/tmp/start_simulator.sh"
    with open(script_path, 'w') as f:
        f.write(script)
    os.chmod(script_path, 0o755)
    
    result = subprocess.run(script_path, capture_output=True, text=True, timeout=3)
    
    if result.stdout.strip():
        pid = result.stdout.strip()
        check = subprocess.run(f"ps -p {pid}", shell=True, capture_output=True)
        if check.returncode == 0:
            print(f" ✅ (PID: {pid})")
            return pid
    
    print(f" ❌")
    return None

def monitor_processing():
    """Monitora processamento em tempo real"""
    print(f"\n{'='*70}")
    print(f"📊 MONITORAMENTO EM TEMPO REAL")
    print(f"{'='*70}")
    print(f"Atualizando a cada 5 segundos... (Ctrl+C para parar)\n")
    
    previous_reads = 0
    previous_alerts = 0
    previous_analyzed = 0
    max_iterations = 20  # 20 x 5s = 100 segundos max
    
    try:
        for i in range(max_iterations):
            # Contar leituras
            cmd_reads = "docker exec iot-mongodb mongosh --quiet --eval 'db.getSiblingDB(\"vehicle_monitoring\").reads.countDocuments()'"
            result = subprocess.run(cmd_reads, shell=True, capture_output=True, text=True)
            reads = int(result.stdout.strip()) if result.stdout.strip() else 0
            
            # Contar alertas
            cmd_alerts = "docker exec iot-mongodb mongosh --quiet --eval 'db.getSiblingDB(\"vehicle_monitoring\").alerts.countDocuments()'"
            result = subprocess.run(cmd_alerts, shell=True, capture_output=True, text=True)
            alerts = int(result.stdout.strip()) if result.stdout.strip() else 0
            
            # Contar analisadas
            cmd_analyzed = "docker exec iot-mongodb mongosh --quiet --eval 'db.getSiblingDB(\"vehicle_monitoring\").reads.countDocuments({analyzed: true})'"
            result = subprocess.run(cmd_analyzed, shell=True, capture_output=True, text=True)
            analyzed = int(result.stdout.strip()) if result.stdout.strip() else 0
            
            # Calcular deltas
            delta_reads = reads - previous_reads
            delta_alerts = alerts - previous_alerts
            delta_analyzed = analyzed - previous_analyzed
            
            # Exibir status
            timestamp = time.strftime("%H:%M:%S")
            print(f"[{timestamp}] 📊 Leituras: {reads}/308 (+{delta_reads}) | "
                  f"🚨 Total de alertas: {alerts} (+{delta_alerts}) | "
                  f"✅ Total analisado: {analyzed} (+{delta_analyzed})")
            
            # Atualizar contadores
            previous_reads = reads
            previous_alerts = alerts
            previous_analyzed = analyzed
            
            # Verificar se completou
            if reads >= 308 and analyzed >= 308:
                print(f"\n✅ Processamento completo!")
                break
            
            # Aguardar próxima iteração
            time.sleep(5)
            
    except KeyboardInterrupt:
        print(f"\n\n⏸️  Monitoramento interrompido pelo usuário")
    
    return True

def validate_results():
    """Valida resultados no MongoDB"""
    print(f"\n{'='*70}")
    print(f"📊 RESULTADOS FINAIS")
    print(f"{'='*70}")
    
    # Contar leituras
    result = subprocess.run(
        "docker exec iot-mongodb mongosh vehicle_monitoring --quiet --eval \"db.reads.countDocuments({})\"",
        shell=True, capture_output=True, text=True
    )
    leituras = result.stdout.strip()
    print(f"📖 Leituras salvas: {leituras}")
    
    # Contar alertas
    result = subprocess.run(
        "docker exec iot-mongodb mongosh vehicle_monitoring --quiet --eval \"db.alerts.countDocuments({})\"",
        shell=True, capture_output=True, text=True
    )
    alertas = result.stdout.strip()
    print(f"🚨 Alertas criados: {alertas}")
    
    # Listar alertas
    if alertas != "0":
        print(f"\n{'='*70}")
        print(f"🚨 ALERTAS DE CLONAGEM DETECTADOS")
        print(f"{'='*70}")
        subprocess.run(
            "docker exec iot-mongodb mongosh vehicle_monitoring --quiet --eval \"db.alerts.find({}, {plate: 1, severity: 1, 'analysis.required_speed_kmh': 1, 'analysis.distance_km': 1, _id: 0}).forEach(a => print('  🚨', a.plate, '|', a.severity, '|', a.analysis.required_speed_kmh.toFixed(1), 'km/h |', a.analysis.distance_km.toFixed(1), 'km'))\"",
            shell=True
        )
    else:
        print(f"\n⚠️  NENHUM ALERTA CRIADO - Investigando...")
        
        # Verificar placas duplicadas
        result = subprocess.run(
            "docker exec iot-mongodb mongosh vehicle_monitoring --quiet --eval \"db.reads.aggregate([{\\$group: {_id: '\\$plate', count: {\\$sum: 1}}}, {\\$match: {count: {\\$gt: 1}}}, {\\$sort: {count: -1}}, {\\$limit: 5}]).toArray()\"",
            shell=True, capture_output=True, text=True
        )
        print(f"\n🔍 Placas com múltiplas detecções:")
        print(result.stdout)
    
    return True

def stop_services():
    """Para serviços Python (Consumer + Analyzer + Simulator)"""
    print(f"\n{'='*70}")
    print(f"🛑 Encerrando serviços Python")
    print(f"{'='*70}")
    subprocess.run("pkill -f mqtt_consumer_service.py", shell=True)
    subprocess.run("pkill -f analyzer_service.py", shell=True)
    subprocess.run("pkill -f camera_simulator.py", shell=True)
    subprocess.run("pkill -f clone_detection_service.py", shell=True)  # Fallback
    print(f"✅ Serviços encerrados")

def main():
    """Função principal"""
    print(f"""
╔══════════════════════════════════════════════════════════════════╗
║          TESTE END-TO-END - CLONE DETECTION SERVICE             ║
║                        Fase 3 - Validação                        ║
╚══════════════════════════════════════════════════════════════════╝
""")
    
    try:
        # 1. Verificar infraestrutura
        if not check_docker():
            print("❌ Docker não está rodando!")
            return 1
        
        if not check_containers():
            print("❌ Containers não estão rodando! Execute: docker-compose up -d")
            return 1
        
        # 2. Limpar banco
        if not clean_database():
            print("❌ Falha ao limpar banco de dados")
            return 1
        
        # 3. Iniciar Consumer Service (Fog)
        if not start_consumer_service():
            print("❌ Falha ao iniciar Consumer Service")
            return 1
        
        # 4. Iniciar Analyzer Service (Cloud)
        if not start_analyzer_service():
            print("❌ Falha ao iniciar Analyzer Service")
            stop_services()
            return 1
        
        # 5. Executar camera simulator
        simulator_pid = run_camera_simulator()
        if not simulator_pid:
            print("❌ Falha ao iniciar Camera Simulator")
            stop_services()
            return 1
        
        # 6. Monitorar processamento em tempo real
        monitor_processing()
        
        # 7. Validar resultados
        validate_results()
        
        # 7. Encerrar
        stop_services()
        
        print(f"""
╔══════════════════════════════════════════════════════════════════╗
║                     ✅ TESTE CONCLUÍDO                           ║
╚══════════════════════════════════════════════════════════════════╝
""")
        return 0
        
    except KeyboardInterrupt:
        print("\n\n⏸️  Teste interrompido pelo usuário")
        stop_services()
        return 1
    except Exception as e:
        print(f"\n❌ Erro fatal: {e}")
        stop_services()
        return 1

if __name__ == "__main__":
    sys.exit(main())
