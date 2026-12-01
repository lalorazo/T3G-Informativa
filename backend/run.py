from app import create_app
import os
from dotenv import load_dotenv

load_dotenv()

app = create_app()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"\n🚀 Servidor corriendo en puerto {port}\n")
    app.run(debug=False, host='0.0.0.0', port=port, use_reloader=False)