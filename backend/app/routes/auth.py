from flask import Blueprint, jsonify, request
from app.utils.database import mongo
from app.config import Config
from datetime import datetime
import bcrypt
import jwt
from bson import ObjectId

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')


# ============================================
# LOGIN
# ============================================
@auth_bp.route('/login', methods=['POST'])
def login():
    try:
        data = request.get_json() or {}
        codigo = data.get('codigo', '').strip()
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')

        if not codigo or not email or not password:
            return jsonify({'error': 'Todos los campos son obligatorios'}), 400

        db = mongo.db
        cliente = db.clientes.find_one({'codigo_cliente': codigo.upper(), 'email': email})

        if not cliente:
            return jsonify({'error': 'Credenciales incorrectas'}), 401

        # 🚀 LA MAGIA ESTÁ AQUÍ: Forzamos a bytes pase lo que pase
        stored_password = cliente['password']
        if isinstance(stored_password, str):
            stored_password = stored_password.encode('utf-8')
        
        # Convertimos la contraseña que ingresa el usuario a bytes
        input_password_bytes = password.encode('utf-8')

        if not bcrypt.checkpw(input_password_bytes, stored_password):
            return jsonify({'error': 'Credenciales incorrectas'}), 401

        if not cliente.get('activo', True):
            return jsonify({'error': 'Cuenta desactivada'}), 403

        rol = cliente.get('rol', 'cliente')
        if rol == 'demo':
            expira = cliente.get('fecha_expiracion')
            if expira and datetime.utcnow() > expira:
                return jsonify({'error': 'Tu demo ha expirado. Contacta al administrador.'}), 403

        token = jwt.encode({
            'cliente_id': str(cliente['_id']),
            'email': cliente['email'],
            'rol': rol,
            'exp': datetime.utcnow().timestamp() + (7 * 24 * 3600)
        }, Config.JWT_SECRET_KEY, algorithm='HS256')

        return jsonify({
            'success': True,
            'token': token,
            'cliente': {
                '_id': str(cliente['_id']),
                'codigo_cliente': cliente.get('codigo_cliente'),
                'nombre': cliente.get('nombre'),
                'email': cliente.get('email'),
                'telefono': cliente.get('telefono', ''),
                'rol': rol,
                'kit_adquirido': cliente.get('kit_adquirido', ''),
                'dispositivos_asignados': cliente.get('dispositivos_asignados', []),
            }
        }), 200

    except Exception as e:
        print(f"❌ Error login: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': 'Error del servidor'}), 500


# ============================================
# VERIFICAR TOKEN
# ============================================
@auth_bp.route('/verify', methods=['GET', 'POST'])
def verify():
    token = request.headers.get('Authorization', '').replace('Bearer ', '')
    if not token:
        data = request.get_json(silent=True) or {}
        token = data.get('token', '')

    if not token:
        return jsonify({'valid': False, 'error': 'Token requerido'}), 401

    try:
        payload = jwt.decode(token, Config.JWT_SECRET_KEY, algorithms=['HS256'])
        cliente = mongo.db.clientes.find_one({'_id': ObjectId(payload['cliente_id'])})
        if not cliente:
            return jsonify({'valid': False, 'error': 'Cliente no encontrado'}), 401

        rol = cliente.get('rol', 'cliente')

        return jsonify({
            'valid': True,
            'cliente': {
                'codigo_cliente': cliente.get('codigo_cliente'),
                'nombre': cliente.get('nombre'),
                'email': cliente.get('email'),
                'rol': rol,
            }
        }), 200

    except jwt.ExpiredSignatureError:
        return jsonify({'valid': False, 'error': 'Token expirado'}), 401
    except jwt.InvalidTokenError:
        return jsonify({'valid': False, 'error': 'Token inválido'}), 401
    except Exception as e:
        return jsonify({'valid': False, 'error': str(e)}), 401


# ============================================
# VERIFICAR CONTRASEÑA (para eliminar dispositivos)
# ============================================
@auth_bp.route('/verificar-password', methods=['POST'])
def verificar_password():
    try:
        data = request.get_json() or {}
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')

        if not email or not password:
            return jsonify({'error': 'Email y contraseña requeridos'}), 400

        cliente = mongo.db.clientes.find_one({'email': email})
        if not cliente:
            return jsonify({'success': False, 'error': 'Usuario no encontrado'}), 404

        stored_password = cliente['password']
        if isinstance(stored_password, str):
            stored_password = stored_password.encode('utf-8')

        if bcrypt.checkpw(password.encode('utf-8'), stored_password):
            return jsonify({'success': True}), 200
        else:
            return jsonify({'success': False, 'error': 'Contraseña incorrecta'}), 401

    except Exception as e:
        print(f"Error verificar-password: {e}")
        return jsonify({'error': 'Error del servidor'}), 500


# ============================================
# ACTUALIZAR PERFIL
# ============================================
@auth_bp.route('/perfil/actualizar', methods=['PUT'])
def actualizar_perfil():
    try:
        data = request.get_json() or {}
        email = data.get('email', '').strip().lower()
        nombre = data.get('nombre', '').strip()
        telefono = data.get('telefono', '').strip()

        if not email or not nombre:
            return jsonify({'error': 'Email y nombre requeridos'}), 400

        result = mongo.db.clientes.update_one(
            {'email': email},
            {'$set': {'nombre': nombre, 'telefono': telefono}}
        )

        if result.matched_count == 0:
            return jsonify({'error': 'Usuario no encontrado'}), 404

        return jsonify({'success': True, 'message': 'Perfil actualizado'}), 200

    except Exception as e:
        print(f"Error actualizar perfil: {e}")
        return jsonify({'error': 'Error del servidor'}), 500


# ============================================
# CAMBIAR CONTRASEÑA
# ============================================
@auth_bp.route('/perfil/cambiar-password', methods=['PUT'])
def cambiar_password():
    try:
        data = request.get_json() or {}
        email = data.get('email', '').strip().lower()
        password_actual = data.get('password_actual', '')
        password_nueva = data.get('password_nueva', '')

        if not email or not password_actual or not password_nueva:
            return jsonify({'error': 'Todos los campos son obligatorios'}), 400

        if len(password_nueva) < 6:
            return jsonify({'error': 'La contraseña debe tener al menos 6 caracteres'}), 400

        cliente = mongo.db.clientes.find_one({'email': email})
        if not cliente:
            return jsonify({'error': 'Usuario no encontrado'}), 404

        stored_password = cliente['password']
        if isinstance(stored_password, str):
            stored_password = stored_password.encode('utf-8')

        if not bcrypt.checkpw(password_actual.encode('utf-8'), stored_password):
            return jsonify({'error': 'Contraseña actual incorrecta'}), 401

        nueva_hash = bcrypt.hashpw(password_nueva.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        mongo.db.clientes.update_one(
            {'email': email},
            {'$set': {'password': nueva_hash}}
        )

        return jsonify({'success': True, 'message': 'Contraseña actualizada'}), 200

    except Exception as e:
        print(f"Error cambiar password: {e}")
        return jsonify({'error': 'Error del servidor'}), 500


# ============================================
# OBTENER PERFIL FRESCO
# ============================================
@auth_bp.route('/perfil', methods=['GET'])
def obtener_perfil():
    email = request.args.get('email')
    if not email:
        return jsonify({'success': False, 'error': 'Email requerido'}), 400

    usuario = mongo.db.clientes.find_one({'email': email})
    if not usuario:
        return jsonify({'success': False, 'error': 'Usuario no encontrado'}), 404

    usuario_data = {
        '_id': str(usuario['_id']),
        'codigo_cliente': usuario.get('codigo_cliente'),
        'nombre': usuario.get('nombre'),
        'email': usuario.get('email'),
        'telefono': usuario.get('telefono'),
        'rol': usuario.get('rol', 'cliente'),
        'kit_adquirido': usuario.get('kit_adquirido'),
        'dispositivos_asignados': usuario.get('dispositivos_asignados', []),
        'direccion_instalacion': usuario.get('direccion_instalacion', {})
    }
    return jsonify({'success': True, 'cliente': usuario_data}), 200