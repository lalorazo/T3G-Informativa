from flask import Blueprint, jsonify, request
from app.utils.database import mongo
from bson import ObjectId
from datetime import datetime
import jwt
from app.config import Config
from functools import wraps

soporte_bp = Blueprint('soporte', __name__, url_prefix='/api/soporte')


def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '').replace('Bearer ', '')
        if not token:
            return jsonify({'error': 'Token requerido'}), 401
        try:
            payload = jwt.decode(token, Config.JWT_SECRET_KEY, algorithms=['HS256'])
            user = mongo.db.clientes.find_one({'_id': ObjectId(payload['cliente_id'])})
            if not user:
                return jsonify({'error': 'Usuario no encontrado'}), 404
            kwargs['user'] = user
            return f(*args, **kwargs)
        except jwt.ExpiredSignatureError:
            return jsonify({'error': 'Token expirado'}), 401
        except jwt.InvalidTokenError:
            return jsonify({'error': 'Token inválido'}), 401
        except Exception as e:
            return jsonify({'error': str(e)}), 401
    return decorated


@soporte_bp.route('/', methods=['POST'])
@token_required
def crear_ticket(user):
    data = request.get_json() or {}
    asunto = data.get('asunto', '').strip()
    mensaje = data.get('mensaje', '').strip()

    if not asunto or not mensaje:
        return jsonify({'error': 'Asunto y mensaje obligatorios'}), 400

    db = mongo.db

    nuevo = {
        'cliente_email': user['email'],
        'cliente_nombre': user.get('nombre', 'Cliente'),
        'asunto': asunto,
        'estado': 'abierto',
        'fecha_creacion': datetime.utcnow(),
        'mensajes': [{
            'autor_email': user['email'],
            'autor_nombre': user.get('nombre', 'Cliente'),
            'autor_rol': user.get('rol', 'cliente'),
            'mensaje': mensaje,
            'fecha': datetime.utcnow(),
        }]
    }

    result = db.tickets_soporte.insert_one(nuevo)

    return jsonify({
        'success': True,
        'ticket_id': str(result.inserted_id),
        'mensaje': 'Ticket creado. Un administrador te responderá pronto.'
    }), 201


@soporte_bp.route('/', methods=['GET'])
@token_required
def listar_tickets(user):
    db = mongo.db
    es_admin = user.get('rol') == 'admin'

    query = {} if es_admin else {'cliente_email': user['email']}
    tickets = list(db.tickets_soporte.find(query).sort('fecha_creacion', -1))

    for t in tickets:
        t['_id'] = str(t['_id'])
        if t.get('fecha_creacion'):
            t['fecha_creacion'] = t['fecha_creacion'].isoformat()
        for m in t.get('mensajes', []):
            if m.get('fecha'):
                m['fecha'] = m['fecha'].isoformat()

    return jsonify(tickets)


@soporte_bp.route('/<ticket_id>', methods=['GET'])
@token_required
def ver_ticket(user, ticket_id):
    db = mongo.db
    try:
        oid = ObjectId(ticket_id)
    except Exception:
        return jsonify({'error': 'ID inválido'}), 400

    ticket = db.tickets_soporte.find_one({'_id': oid})
    if not ticket:
        return jsonify({'error': 'Ticket no encontrado'}), 404

    if user.get('rol') != 'admin' and ticket['cliente_email'] != user['email']:
        return jsonify({'error': 'No autorizado'}), 403

    ticket['_id'] = str(ticket['_id'])
    if ticket.get('fecha_creacion'):
        ticket['fecha_creacion'] = ticket['fecha_creacion'].isoformat()
    for m in ticket.get('mensajes', []):
        if m.get('fecha'):
            m['fecha'] = m['fecha'].isoformat()

    return jsonify(ticket)


@soporte_bp.route('/<ticket_id>/responder', methods=['POST'])
@token_required
def responder_ticket(user, ticket_id):
    data = request.get_json() or {}
    mensaje = data.get('mensaje', '').strip()

    if not mensaje:
        return jsonify({'error': 'Mensaje vacío'}), 400

    db = mongo.db
    try:
        oid = ObjectId(ticket_id)
    except Exception:
        return jsonify({'error': 'ID inválido'}), 400

    ticket = db.tickets_soporte.find_one({'_id': oid})
    if not ticket:
        return jsonify({'error': 'Ticket no encontrado'}), 404

    if user.get('rol') != 'admin' and ticket['cliente_email'] != user['email']:
        return jsonify({'error': 'No autorizado'}), 403

    nuevo = {
        'autor_email': user['email'],
        'autor_nombre': user.get('nombre', 'Usuario'),
        'autor_rol': user.get('rol', 'cliente'),
        'mensaje': mensaje,
        'fecha': datetime.utcnow(),
    }

    update = {'$push': {'mensajes': nuevo}}
    if user.get('rol') == 'admin' and ticket.get('estado') == 'abierto':
        update['$set'] = {'estado': 'en_proceso'}

    db.tickets_soporte.update_one({'_id': oid}, update)

    return jsonify({'success': True, 'mensaje': 'Respuesta enviada'})


@soporte_bp.route('/<ticket_id>/estado', methods=['PUT'])
@token_required
def cambiar_estado(user, ticket_id):
    if user.get('rol') != 'admin':
        return jsonify({'error': 'Solo admin'}), 403

    data = request.get_json() or {}
    nuevo_estado = data.get('estado')

    if nuevo_estado not in ['abierto', 'en_proceso', 'cerrado']:
        return jsonify({'error': 'Estado inválido'}), 400

    db = mongo.db
    try:
        oid = ObjectId(ticket_id)
    except Exception:
        return jsonify({'error': 'ID inválido'}), 400

    result = db.tickets_soporte.update_one({'_id': oid}, {'$set': {'estado': nuevo_estado}})

    if result.matched_count == 0:
        return jsonify({'error': 'No encontrado'}), 404

    return jsonify({'success': True})