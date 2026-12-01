from flask import Blueprint, Response, request, jsonify
import cv2
import requests
from app.utils.database import mongo
from bson import ObjectId

camaras_bp = Blueprint('camaras', __name__, url_prefix='/api/camaras')

def generate_frames(rtsp_url):
    cap = cv2.VideoCapture(rtsp_url)
    if not cap.isOpened():
        print(f"❌ No se pudo conectar a la cámara: {rtsp_url}")
        return
    while True:
        success, frame = cap.read()
        if not success:
            break
        else:
            ret, buffer = cv2.imencode('.jpg', frame)
            frame_bytes = buffer.tobytes()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

@camaras_bp.route('/video_feed/<identificador>', methods=['GET'])
def video_feed(identificador):
    cliente = mongo.db.clientes.find_one({"dispositivos_asignados.id": identificador})
    if not cliente:
        cliente = mongo.db.clientes.find_one({"sensores_asignados.identificador": identificador})
        
    if not cliente:
        return "Cámara no encontrada en la base de datos", 404
        
    dispositivos = cliente.get('dispositivos_asignados', []) + cliente.get('sensores_asignados', [])
    camara = next((s for s in dispositivos if s.get('id') == identificador or s.get('identificador') == identificador), None)
    
    if not camara or 'rtsp_url' not in camara:
        return "URL RTSP no configurada para esta cámara", 404

    return Response(generate_frames(camara['rtsp_url']), mimetype='multipart/x-mixed-replace; boundary=frame')

@camaras_bp.route('/agregar', methods=['POST'])
def agregar_camara():
    data = request.get_json()
    email = data.get('email')
    rtsp_url = data.get('rtsp_url')
    ubicacion = data.get('ubicacion', 'Nueva Cámara')

    if not email or not rtsp_url:
        return jsonify({"error": "Faltan datos"}), 400

    nuevo_id = f"CAM-{str(ObjectId())[-4:].upper()}"
    nueva_camara = {
        "tipo": "camara",
        "id": nuevo_id,
        "ubicacion": ubicacion,
        "rtsp_url": rtsp_url
    }

    try:
        resultado = mongo.db.clientes.update_one(
            {"email": email},
            {"$push": {"dispositivos_asignados": nueva_camara}}
        )
        if resultado.modified_count > 0:
            return jsonify({"success": True, "camara": nueva_camara}), 200
        return jsonify({"error": "Cliente no encontrado"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@camaras_bp.route('/eliminar/<identificador>', methods=['DELETE'])
def eliminar_camara(identificador):
    print(f"\n🗑️ Intentando eliminar cámara: {identificador}")
    
    try:
        res1 = mongo.db.clientes.update_one(
            {"dispositivos_asignados.id": identificador},
            {"$pull": {"dispositivos_asignados": {"id": identificador}}}
        )
        
        if res1.modified_count == 0:
            mongo.db.clientes.update_one(
                {"dispositivos_asignados.identificador": identificador},
                {"$pull": {"dispositivos_asignados": {"identificador": identificador}}}
            )
            
        return jsonify({"success": True, "message": "Petición de borrado procesada"}), 200
        
    except Exception as e:
        print(f"❌ Error al eliminar: {e}")
        return jsonify({"success": False, "error": str(e)}), 500

# ==========================================
# RUTA PARA MOVER LA CÁMARA (Específico V380 Pro)
# ==========================================
@camaras_bp.route('/mover', methods=['POST'])
def mover_camara():
    data = request.get_json()
    email = data.get('email')
    camara_id = data.get('id')
    direccion = data.get('direccion')

    if not email or not camara_id or not direccion:
        return jsonify({"error": "Faltan datos"}), 400

    cliente = mongo.db.clientes.find_one({"email": email})
    if not cliente:
        return jsonify({"error": "Cliente no encontrado"}), 404

    dispositivos = cliente.get('dispositivos_asignados', [])
    camara = next((c for c in dispositivos if c.get('id') == camara_id), None)
    
    if not camara or 'rtsp_url' not in camara:
        return jsonify({"error": "Cámara no encontrada"}), 404

    try:
        # Extraer la IP de la URL RTSP
        url_limpia = camara['rtsp_url'].replace('rtsp://', '')
        ip = url_limpia.split('@')[-1].split(':')[0]

        # Mapeo de direcciones a comandos de V380
        # 0=Arriba, 2=Derecha, 4=Abajo, 6=Izquierda
        comando = None
        if direccion == 'arriba': comando = 0
        elif direccion == 'derecha': comando = 2
        elif direccion == 'abajo': comando = 4
        elif direccion == 'izquierda': comando = 6

        if direccion == 'detener':
            # Comando para detener el movimiento
            url = f"http://{ip}:8899/onvif/ptz?cmd=stop"
            requests.get(url, timeout=2)
            return jsonify({"success": True, "message": "Movimiento detenido"}), 200

        if comando is not None:
            # Enviar comando de movimiento
            url = f"http://{ip}:8899/onvif/ptz?cmd={comando}"
            print(f"🎮 Enviando comando a V380: {url}")
            requests.get(url, timeout=2)
            return jsonify({"success": True, "message": f"Moviendo {direccion}"}), 200
            
        return jsonify({"error": "Dirección no válida"}), 400

    except Exception as e:
        print(f"❌ Error al mover cámara V380: {e}")
        return jsonify({"success": False, "error": str(e)}), 500