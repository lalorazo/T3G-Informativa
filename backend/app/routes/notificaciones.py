from flask import Blueprint, jsonify, request
from app.utils.database import mongo
from bson import ObjectId
import jwt
from app.config import Config
from functools import wraps

notif_bp = Blueprint('notificaciones', __name__, url_prefix='/api/notificaciones')


# Reutilizamos el mismo patrón que admin
def token_required_cliente(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '').replace('Bearer ', '')

        if not token:
            return jsonify({'error': 'Token requerido'}), 401

        try:
            payload = jwt.decode(token, Config.JWT_SECRET_KEY, algorithms=['HS256'])
            db = mongo.db
            cliente = db.clientes.find_one({'_id': ObjectId(payload['cliente_id'])})

            if not cliente:
                return jsonify({'error': 'Cliente no encontrado'}), 404

            kwargs['cliente'] = cliente
            return f(*args, **kwargs)

        except jwt.ExpiredSignatureError:
            return jsonify({'error': 'Token expirado'}), 401
        except jwt.InvalidTokenError:
            return jsonify({'error': 'Token inválido'}), 401
        except Exception as e:
            return jsonify({'error': str(e)}), 401

    return decorated


@notif_bp.route('/', methods=['GET'])
@token_required_cliente
def mis_notificaciones(cliente):
    """Devuelve las notificaciones del cliente logueado."""
    db = mongo.db

    notis = list(db.notificaciones.find(
        {'cliente_email': cliente['email']}
    ).sort('fecha', -1).limit(50))

    for n in notis:
        n['_id'] = str(n['_id'])
        if n.get('fecha'):
            n['fecha'] = n['fecha'].isoformat()

    no_leidas = sum(1 for n in notis if not n.get('leida', False))

    return jsonify({
        'notificaciones': notis,
        'no_leidas': no_leidas
    })


@notif_bp.route('/<notif_id>/leer', methods=['PUT'])
@token_required_cliente
def marcar_leida(cliente, notif_id):
    db = mongo.db

    try:
        oid = ObjectId(notif_id)
    except Exception:
        return jsonify({'error': 'ID inválido'}), 400

    result = db.notificaciones.update_one(
        {'_id': oid, 'cliente_email': cliente['email']},
        {'$set': {'leida': True}}
    )

    if result.matched_count == 0:
        return jsonify({'error': 'Notificación no encontrada'}), 404

    return jsonify({'success': True})


@notif_bp.route('/leer-todas', methods=['PUT'])
@token_required_cliente
def marcar_todas_leidas(cliente):
    db = mongo.db
    result = db.notificaciones.update_many(
        {'cliente_email': cliente['email'], 'leida': False},
        {'$set': {'leida': True}}
    )
    return jsonify({'success': True, 'actualizadas': result.modified_count})