from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from app.config import Config
from app.utils.database import init_db, mongo
import os

FRONTEND_FOLDER = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..', '..', 'frontend')
)


def create_app():
    app = Flask(__name__, static_folder=FRONTEND_FOLDER, static_url_path='')

    # ✅ Usamos la clase Config en lugar de valores hardcodeados
    app.config['MONGODB_URI'] = Config.MONGODB_URI
    app.config['MONGODB_DB'] = Config.MONGODB_DB
    app.config['SECRET_KEY'] = Config.SECRET_KEY
    app.config['JWT_SECRET_KEY'] = Config.JWT_SECRET_KEY

    print("\n" + "=" * 60)
    print("🔧 CONFIGURACIÓN")
    print("=" * 60)
    print(f"   MONGODB_DB:      {app.config['MONGODB_DB']}")
    print(f"   MONGODB_URI:     {str(app.config['MONGODB_URI'])[:30]}...")
    print(f"   FRONTEND_FOLDER: {FRONTEND_FOLDER}")
    print(f"   ¿Existe?:        {os.path.exists(FRONTEND_FOLDER)}")
    print("=" * 60 + "\n")

    CORS(app, resources={r"/*": {"origins": "*"}})

    print("📡 Inicializando MongoDB...")
    init_db(app)

    # Registrar blueprints
    from app.routes.auth import auth_bp
    from app.routes.kits import kits_bp
    from app.routes.demo import demo_bp
    from app.routes.admin import admin_bp
    from app.routes.camaras import camaras_bp
    from app.routes.sensores import sensores_bp
    from app.routes.notificaciones import notif_bp
    from app.routes.soporte import soporte_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(kits_bp)
    app.register_blueprint(demo_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(camaras_bp)
    app.register_blueprint(sensores_bp)
    app.register_blueprint(notif_bp)
    app.register_blueprint(soporte_bp)

    @app.route('/api/health', methods=['GET'])
    def health_check():
        return jsonify({
            'status': 'ok',
            'mongodb': 'connected' if mongo.db is not None else 'disconnected',
            'message': 'Servidor T3G funcionando'
        })

    @app.route('/')
    def serve_index():
        return send_from_directory(FRONTEND_FOLDER, 'index.html')

    @app.route('/<path:filename>')
    def serve_static(filename):
        if filename.startswith('api/'):
            return jsonify({'error': 'Not found'}), 404
        file_path = os.path.join(FRONTEND_FOLDER, filename)
        if os.path.isfile(file_path):
            return send_from_directory(FRONTEND_FOLDER, filename)
        if '.' not in os.path.basename(filename):
            return send_from_directory(FRONTEND_FOLDER, 'index.html')
        return jsonify({'error': 'Archivo no encontrado', 'path': filename}), 404

    return app