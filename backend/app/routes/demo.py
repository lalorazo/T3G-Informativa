from flask import Blueprint, request, jsonify
from app.models.solicitud_demo import SolicitudDemo
from app.utils.database import mongo
from app.config import Config
from bson import ObjectId
from datetime import datetime, timedelta
import urllib.parse
import jwt
import bcrypt
import os
from functools import wraps

demo_bp = Blueprint('demo', __name__, url_prefix='/api/demo')


def token_required_admin(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '').replace('Bearer ', '')
        if not token:
            return jsonify({'error': 'Token requerido'}), 401
        try:
            payload = jwt.decode(token, Config.JWT_SECRET_KEY, algorithms=['HS256'])
            admin = mongo.db.clientes.find_one({'_id': ObjectId(payload['cliente_id'])})
            if not admin or admin.get('rol') != 'admin':
                return jsonify({'error': 'Solo admin'}), 403
            kwargs['admin'] = admin
            return f(*args, **kwargs)
        except jwt.ExpiredSignatureError:
            return jsonify({'error': 'Token expirado'}), 401
        except jwt.InvalidTokenError:
            return jsonify({'error': 'Token inválido'}), 401
        except Exception as e:
            return jsonify({'error': str(e)}), 401
    return decorated


@demo_bp.route('/solicitar', methods=['POST'])
def solicitar():
    try:
        data = request.get_json() or {}
        required = ['nombre', 'email', 'telefono', 'mensaje']
        for field in required:
            if field not in data or not data[field]:
                return jsonify({'error': f'El campo {field} es requerido'}), 400

        solicitud = SolicitudDemo.create(data)

        mailto = f"mailto:{Config.DEMO_EMAIL_DESTINO}"
        subject = urllib.parse.quote(f"Solicitud de Demo - {data['nombre']}")
        body = urllib.parse.quote(
            f"Nombre: {data['nombre']}\n"
            f"Email: {data['email']}\n"
            f"Teléfono: {data['telefono']}\n"
            f"Empresa: {data.get('empresa', 'No especificada')}\n"
            f"Kit de interés: {data.get('kit_interes', 'No especificado')}\n\n"
            f"Mensaje:\n{data['mensaje']}"
        )

        return jsonify({
            'success': True,
            'message': 'Solicitud recibida',
            'solicitud': solicitud,
            'mailto': f"{mailto}?subject={subject}&body={body}"
        }), 201

    except Exception as e:
        print(f"Error en demo: {e}")
        return jsonify({'error': 'Error del servidor'}), 500


@demo_bp.route('/admin/lista', methods=['GET'])
@token_required_admin
def listar_demos_admin(admin):
    try:
        demos = list(mongo.db.solicitudes_demo.find({}).sort('fecha_solicitud', -1))
        for d in demos:
            d['_id'] = str(d['_id'])
            if d.get('fecha_solicitud'):
                d['fecha_solicitud'] = d['fecha_solicitud'].isoformat()
            creds = d.get('credenciales_enviadas')
            if creds and creds.get('fecha_envio'):
                creds['fecha_envio'] = creds['fecha_envio'].isoformat()
        return jsonify(demos), 200
    except Exception as e:
        return jsonify({'error': 'Error del servidor'}), 500


@demo_bp.route('/admin/enviar-acceso', methods=['POST'])
@token_required_admin
def enviar_acceso_demo(admin):
    try:
        data = request.get_json() or {}
        demo_id = data.get('demo_id')

        if not demo_id:
            return jsonify({'error': 'demo_id requerido'}), 400

        try:
            oid = ObjectId(demo_id)
        except Exception:
            return jsonify({'error': 'ID inválido'}), 400

        demo = mongo.db.solicitudes_demo.find_one({'_id': oid})
        if not demo:
            return jsonify({'error': 'Solicitud no encontrada'}), 404

        # Limpiamos el ID para que no tenga caracteres invisibles
        id_corto = str(demo_id)[-6:].upper().strip()
        id_corto = ''.join(c for c in id_corto if c.isalnum())

        codigo_demo = f"DEMO-{id_corto}"
        email_demo = f"demo_{id_corto.lower()}@argosvision.local"
        password_temporal = f"Demo{datetime.now().strftime('%d%m%y')}!"

        existente = mongo.db.clientes.find_one({'email': email_demo})

        # Hash de contraseña
        password_hash = bcrypt.hashpw(password_temporal.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        fecha_expiracion = datetime.utcnow() + timedelta(days=7)

        if not existente:
            mongo.db.clientes.insert_one({
                'codigo_cliente': codigo_demo,
                'nombre': f'Demo - {demo.get("nombre", "Invitado")}',
                'email': email_demo,
                'telefono': demo.get('telefono', ''),
                'password': password_hash,
                'rol': 'demo',
                'kit_adquirido': demo.get('kit_interes', 'Demo'),
                'dispositivos_asignados': [],
                'fecha_registro': datetime.utcnow(),
                'fecha_expiracion': fecha_expiracion,
                'activo': True,
                'es_invitado': True,
            })
        else:
            mongo.db.clientes.update_one(
                {'email': email_demo},
                {'$set': {
                    'password': password_hash,
                    'fecha_expiracion': fecha_expiracion,
                }}
            )

        # ✅ Link de acceso: usa FRONTEND_URL si existe, si no, el host actual
        frontend_url = os.getenv('FRONTEND_URL', '').rstrip('/')
        if frontend_url:
            link_acceso = f"{frontend_url}/"
        else:
            base_url = request.host_url.rstrip('/')
            link_acceso = f"{base_url}/"

        mongo.db.solicitudes_demo.update_one(
            {'_id': oid},
            {'$set': {
                'estado': 'enviado',
                'link_enviado': True,
                'credenciales_enviadas': {
                    'codigo': codigo_demo,
                    'email': email_demo,
                    'password': password_temporal,
                    'link': link_acceso,
                    'fecha_envio': datetime.utcnow(),
                }
            }}
        )

        mongo.db.notificaciones.insert_one({
            'cliente_email': email_demo,
            'titulo': '¡Bienvenido a tu demo de ARGOSVISION!',
            'mensaje': f'Hola {demo.get("nombre", "Invitado")}, tienes acceso por 7 días. Explora el panel de cliente.',
            'leida': False,
            'fecha': datetime.utcnow(),
            'enviada_por': str(admin['_id']),
        })

        mensaje_whatsapp = (
            f"¡Hola {demo.get('nombre', '')}! 👋\n\n"
            f"Aquí tienes tu acceso a la demo de ARGOSVISION:\n\n"
            f"🔗 Link: {link_acceso}\n"
            f"👤 Código: {codigo_demo}\n"
            f"📧 Email: {email_demo}\n"
            f"🔑 Contraseña: {password_temporal}\n\n"
            f"⏱️ Válido por 7 días.\n"
        )

        telefono_limpio = ''.join(filter(str.isdigit, demo.get('telefono', '')))
        whatsapp_url = None
        if telefono_limpio and len(telefono_limpio) >= 10:
            if not telefono_limpio.startswith('52'):
                telefono_limpio = '52' + telefono_limpio
            whatsapp_url = f"https://wa.me/{telefono_limpio}?text={urllib.parse.quote(mensaje_whatsapp)}"

        return jsonify({
            'success': True,
            'credenciales': {
                'codigo': codigo_demo,
                'email': email_demo,
                'password': password_temporal,
                'link': link_acceso,
            },
            'whatsapp_url': whatsapp_url,
            'mensaje_texto': mensaje_whatsapp,
        }), 200

    except Exception as e:
        print(f"Error enviando acceso demo: {e}")
        return jsonify({'error': f'Error del servidor: {str(e)}'}), 500


@demo_bp.route('/admin/credenciales/<demo_id>', methods=['GET'])
@token_required_admin
def get_credenciales_demo(admin, demo_id):
    try:
        oid = ObjectId(demo_id)
    except Exception:
        return jsonify({'error': 'ID inválido'}), 400

    demo = mongo.db.solicitudes_demo.find_one({'_id': oid})
    if not demo:
        return jsonify({'error': 'No encontrada'}), 404

    creds = demo.get('credenciales_enviadas')
    if not creds:
        return jsonify({'error': 'No se han enviado credenciales aún'}), 404

    if isinstance(creds.get('fecha_envio'), datetime):
        creds['fecha_envio'] = creds['fecha_envio'].isoformat()

    return jsonify({
        'credenciales': creds,
        'demo': {
            'nombre': demo.get('nombre'),
            'email': demo.get('email'),
            'telefono': demo.get('telefono'),
        }
    }), 200