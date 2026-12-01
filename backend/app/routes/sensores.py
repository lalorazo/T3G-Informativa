from flask import Blueprint, request, jsonify
import tinytuya
from app.utils.database import mongo
from bson import ObjectId

sensores_bp = Blueprint('sensores', __name__, url_prefix='/api/sensores')

@sensores_bp.route('/puerta', methods=['GET'])
def estado_puerta():
    ip = request.args.get('ip')
    dev_id = request.args.get('id')
    key = request.args.get('key')

    if not ip or not dev_id or not key:
        return jsonify({"error": "Faltan datos del sensor"}), 400

    try:
        sensor = tinytuya.Device(dev_id, ip, key, version=3.3)
        data = sensor.status()
        
        estado_contacto = data['dps'].get('1') 
        
        if estado_contacto is not None:
            puerta_abierta = not estado_contacto
            return jsonify({
                "puerta_abierta": puerta_abierta,
                "mensaje": "¡Puerta ABIERTA!" if puerta_abierta else "Puerta cerrada"
            })
        else:
            return jsonify({"error": "No se pudo leer el estado"}), 500
            
    except Exception as e:
        return jsonify({"error": "No se pudo conectar", "detalle": str(e)}), 500

@sensores_bp.route('/agregar', methods=['POST'])
def agregar_sensor():
    data = request.get_json()
    email = data.get('email')
    ip = data.get('ip')
    dev_id = data.get('dev_id')
    key = data.get('key')
    ubicacion = data.get('ubicacion', 'Nuevo Sensor')

    if not email or not ip or not dev_id or not key:
        return jsonify({"error": "Faltan datos"}), 400

    nuevo_id = f"SENS-{str(ObjectId())[-4:].upper()}"

    nuevo_sensor = {
        "tipo": "sensor_puerta",
        "id": nuevo_id,
        "ubicacion": ubicacion,
        "ip": ip,
        "dev_id": dev_id,
        "key": key
    }

    try:
        resultado = mongo.db.clientes.update_one(
            {"email": email},
            {"$push": {"dispositivos_asignados": nuevo_sensor}}
        )

        if resultado.modified_count > 0:
            return jsonify({"success": True, "sensor": nuevo_sensor}), 200
        else:
            return jsonify({"error": "Cliente no encontrado"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ==========================================
# RUTA PARA ELIMINAR (Corregida sin CORS)
# ==========================================
@sensores_bp.route('/eliminar/<identificador>', methods=['DELETE'])
def eliminar_sensor(identificador):
    print(f"\n🗑️ Intentando eliminar sensor con ID: {identificador}")
    
    try:
        resultado = mongo.db.clientes.update_one(
            {"dispositivos_asignados.id": identificador},
            {"$pull": {"dispositivos_asignados": {"id": identificador}}}
        )
        
        if resultado.modified_count == 0:
            resultado = mongo.db.clientes.update_one(
                {"dispositivos_asignados.identificador": identificador},
                {"$pull": {"dispositivos_asignados": {"identificador": identificador}}}
            )

        if resultado.modified_count > 0:
            print("✅ Sensor eliminado de MongoDB")
            return jsonify({"success": True, "message": "Sensor eliminado"}), 200
        else:
            print("⚠️ Sensor no encontrado")
            return jsonify({"success": True, "message": "Sensor no encontrado, pero se continua"}), 200
            
    except Exception as e:
        print(f"❌ Error en MongoDB al eliminar sensor: {e}")
        return jsonify({"success": False, "error": str(e)}), 500