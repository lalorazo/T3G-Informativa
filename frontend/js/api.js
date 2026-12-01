// ============================================
// api.js - Cliente HTTP para el backend Flask
// Detecta el host automáticamente:
//   - En localhost → http://localhost:5000/api
//   - En móvil por IP → http://192.168.x.x:5000/api
// ============================================

const API_URL = `${window.location.protocol}//${window.location.hostname}:5000/api`;

console.log('🌐 API_URL:', API_URL);

async function apiRequest(endpoint, method = 'GET', data = null, token = null) {
    const headers = {
        'Content-Type': 'application/json',
    };

    if (token) {
        headers['Authorization'] = `Bearer ${token}`;
    }

    const config = {
        method,
        headers,
    };

    if (data) {
        config.body = JSON.stringify(data);
    }

    // Timeout de 10s para evitar cuelgues
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 10000);
    config.signal = controller.signal;

    try {
        const response = await fetch(`${API_URL}${endpoint}`, config);
        clearTimeout(timeoutId);

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || 'Error en la petición');
        }

        return result;
    } catch (error) {
        clearTimeout(timeoutId);

        if (error.name === 'AbortError') {
            throw new Error('El servidor tardó mucho en responder.');
        }
        if (!navigator.onLine) {
            throw new Error('Sin conexión a internet.');
        }
        console.error('API Error:', error);
        throw error;
    }
}

// Autenticación
async function login(codigo, email, password) {
    return apiRequest('/auth/login', 'POST', { codigo, email, password });
}

async function verifyToken(token) {
    return apiRequest('/auth/verify', 'GET', null, token);
}

// Kits
async function getKits() {
    return apiRequest('/kits/');
}

async function getKitDestacado() {
    return apiRequest('/kits/destacado');
}

// Demo
async function solicitarDemo(data) {
    return apiRequest('/demo/solicitar', 'POST', data);
}