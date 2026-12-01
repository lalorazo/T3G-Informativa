from flask import Blueprint, jsonify, request
from app.utils.database import mongo
from bson import ObjectId
from datetime import datetime
import jwt
import bcrypt
from app.config import Config
from functools import wraps

admin_bp = Blueprint('admin', __name__, url_prefix='/api/admin')


# ============================================
# MIDDLEWARE (el tuyo, sin cambios)
# ============================================
def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '').replace('Bearer ', '')

        if not token:
            return jsonify({'error': 'Token requerido'}), 401

        try:
            payload = jwt.decode(token, Config.JWT_SECRET_KEY, algorithms=['HS256'])
            db = mongo.db
            admin = db.clientes.find_one({'_id': ObjectId(payload['cliente_id'])})

            if not admin or admin.get('rol') != 'admin':
                return jsonify({'error': 'Acceso no autorizado'}), 403

            kwargs['admin_id'] = payload['cliente_id']
            return f(*args, **kwargs)

        except jwt.ExpiredSignatureError:
            return jsonify({'error': 'Token expirado'}), 401
        except jwt.InvalidTokenError:
            return jsonify({'error': 'Token inválido'}), 401
        except Exception as e:
            return jsonify({'error': str(e)}), 401

    return decorated


# ============================================
# CLIENTES (ya existente)
# ============================================
@admin_bp.route('/clientes', methods=['GET'])
@token_required
def get_clientes(admin_id):
    try:
        db = mongo.db
        clientes = list(db.clientes.find())

        for cliente in clientes:
            cliente['_id'] = str(cliente['_id'])
            if 'password' in cliente:
                del cliente['password']
            if 'fecha_registro' in cliente and cliente['fecha_registro']:
                cliente['fecha_registro'] = cliente['fecha_registro'].isoformat()

        return jsonify(clientes), 200

    except Exception as e:
        print(f"Error obteniendo clientes: {e}")
        return jsonify({'error': 'Error del servidor'}), 500


# ============================================
# ✨ NUEVO: CREAR CLIENTE
# ============================================
@admin_bp.route('/clientes', methods=['POST'])
@token_required
def crear_cliente(admin_id):
    try:
        data = request.get_json() or {}

        # Validar campos obligatorios
        for campo in ['codigo_cliente', 'nombre', 'email', 'password']:
            if not data.get(campo):
                return jsonify({'error': f'El campo "{campo}" es obligatorio'}), 400

        db = mongo.db
        email = data['email'].strip().lower()
        codigo = data['codigo_cliente'].strip().upper()

        # Verificar duplicados
        if db.clientes.find_one({'email': email}):
            return jsonify({'error': 'Ya existe un cliente con ese email'}), 409

        if db.clientes.find_one({'codigo_cliente': codigo}):
            return jsonify({'error': 'Ya existe un cliente con ese código'}), 409

        # Hashear contraseña
        password_hash = bcrypt.hashpw(
            data['password'].encode('utf-8'),
            bcrypt.gensalt()
        ).decode('utf-8')

        nuevo_cliente = {
            'codigo_cliente': codigo,
            'nombre': data['nombre'].strip(),
            'email': email,
            'telefono': data.get('telefono', '').strip(),
            'password': password_hash,
            'rol': data.get('rol', 'cliente'),
            'kit_adquirido': data.get('kit_adquirido', ''),
            'dispositivos_asignados': [],
            'fecha_registro': datetime.utcnow(),
            'activo': True,
        }

        result = db.clientes.insert_one(nuevo_cliente)

        return jsonify({
            'success': True,
            'message': 'Cliente creado correctamente',
            'cliente': {
                '_id': str(result.inserted_id),
                'codigo_cliente': codigo,
                'nombre': nuevo_cliente['nombre'],
                'email': email,
                'rol': nuevo_cliente['rol'],
            }
        }), 201

    except Exception as e:
        print(f"Error creando cliente: {e}")
        return jsonify({'error': f'Error del servidor: {str(e)}'}), 500


# ============================================
# ✨ NUEVO: ELIMINAR CLIENTE
# ============================================
@admin_bp.route('/clientes/<cliente_id>', methods=['DELETE'])
@token_required
def eliminar_cliente(admin_id, cliente_id):
    try:
        db = mongo.db

        try:
            oid = ObjectId(cliente_id)
        except Exception:
            return jsonify({'error': 'ID inválido'}), 400

        cliente = db.clientes.find_one({'_id': oid})
        if not cliente:
            return jsonify({'error': 'Cliente no encontrado'}), 404

        # No permitir eliminar admins
        if cliente.get('rol') == 'admin':
            return jsonify({'error': 'No puedes eliminar a un administrador'}), 403

        # Eliminar también sus notificaciones
        db.notificaciones.delete_many({'cliente_email': cliente['email']})

        # Eliminar cliente
        db.clientes.delete_one({'_id': oid})

        return jsonify({'success': True, 'message': 'Cliente eliminado correctamente'}), 200

    except Exception as e:
        print(f"Error eliminando cliente: {e}")
        return jsonify({'error': f'Error del servidor: {str(e)}'}), 500


# ============================================
# STATS (el tuyo, sin cambios)
# ============================================
@admin_bp.route('/stats', methods=['GET'])
@token_required
def get_stats(admin_id):
    try:
        db = mongo.db

        total_clientes = db.clientes.count_documents({})
        total_kits = db.kits.count_documents({})

        kits = list(db.kits.find())
        total_camaras = sum(kit.get('sensores', {}).get('camaras', 0) for kit in kits)

        # ⚠️ OJO: tu colección se llama "solicitudes_demo" en el código
        solicitudes_pendientes = db.solicitudes_demo.count_documents({'estado': 'pendiente'})

        return jsonify({
            'total_clientes': total_clientes,
            'total_kits': total_kits,
            'total_camaras': total_camaras,
            'solicitudes_pendientes': solicitudes_pendientes
        }), 200

    except Exception as e:
        print(f"Error obteniendo stats: {e}")
        return jsonify({'error': 'Error del servidor'}), 500


# ============================================
# KITS (el tuyo, sin cambios)
# ============================================
@admin_bp.route('/kits', methods=['GET'])
@token_required
def get_kits_admin(admin_id):
    try:
        db = mongo.db
        kits = list(db.kits.find())

        for kit in kits:
            kit['_id'] = str(kit['_id'])

        return jsonify(kits), 200

    except Exception as e:
        print(f"Error obteniendo kits: {e}")
        return jsonify({'error': 'Error del servidor'}), 500


# ============================================
# DEMOS (el tuyo, sin cambios)
# ============================================
@admin_bp.route('/demos', methods=['GET'])
@token_required
def get_demos(admin_id):
    try:
        db = mongo.db
        demos = list(db.solicitudes_demo.find().sort('fecha_solicitud', -1))

        for demo in demos:
            demo['_id'] = str(demo['_id'])
            if 'fecha_solicitud' in demo and demo['fecha_solicitud']:
                demo['fecha_solicitud'] = demo['fecha_solicitud'].isoformat()

        return jsonify(demos), 200

    except Exception as e:
        print(f"Error obteniendo demos: {e}")
        return jsonify({'error': 'Error del servidor'}), 500


# ============================================
# ✨ NUEVO: ENVIAR NOTIFICACIÓN A CLIENTES
# ============================================
@admin_bp.route('/notificaciones', methods=['POST'])
@token_required
def enviar_notificacion(admin_id):
    try:
        data = request.get_json() or {}

        titulo = data.get('titulo', '').strip()
        mensaje = data.get('mensaje', '').strip()
        destinatarios = data.get('destinatarios', [])  # lista de emails o ["todos"]

        if not titulo or not mensaje:
            return jsonify({'error': 'Título y mensaje son obligatorios'}), 400

        if not destinatarios:
            return jsonify({'error': 'Selecciona al menos un destinatario'}), 400

        db = mongo.db

        # Si es "todos", obtener todos los emails
        if 'todos' in destinatarios:
            emails = [c['email'] for c in db.clientes.find(
                {'rol': 'cliente'}, {'email': 1}
            )]
        else:
            emails = destinatarios

        if not emails:
            return jsonify({'error': 'No hay clientes para notificar'}), 400

        # Crear notificación por cada cliente
        notificaciones = []
        for email in emails:
            notificaciones.append({
                'cliente_email': email,
                'titulo': titulo,
                'mensaje': mensaje,
                'leida': False,
                'fecha': datetime.utcnow(),
                'enviada_por': str(admin_id),
            })

        result = db.notificaciones.insert_many(notificaciones)

        return jsonify({
            'success': True,
            'message': f'Notificación enviada a {len(result.inserted_ids)} cliente(s)',
            'total_enviadas': len(result.inserted_ids)
        }), 201

    except Exception as e:
        print(f"Error enviando notificación: {e}")
        return jsonify({'error': f'Error del servidor: {str(e)}'}), 500


# ============================================
# ✨ NUEVO: LISTAR NOTIFICACIONES ENVIADAS
# ============================================
@admin_bp.route('/notificaciones', methods=['GET'])
@token_required
def listar_notificaciones_enviadas(admin_id):
    try:
        db = mongo.db
        notis = list(db.notificaciones.find({}).sort('fecha', -1).limit(100))

        for n in notis:
            n['_id'] = str(n['_id'])
            if 'fecha' in n and n['fecha']:
                n['fecha'] = n['fecha'].isoformat()

        return jsonify(notis), 200

    except Exception as e:
        print(f"Error listando notificaciones: {e}")
        return jsonify({'error': 'Error del servidor'}), 500