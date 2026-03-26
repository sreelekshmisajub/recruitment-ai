const API_BASE = '/api';

function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

function extractErrorMessage(error) {
    if (!error) return 'Request failed';
    if (typeof error === 'string') return error;
    if (error.detail) return error.detail;
    if (error.error) return error.error;
    if (error.reason) return error.reason;

    const entries = Object.entries(error);
    if (entries.length) {
        const [field, message] = entries[0];
        if (Array.isArray(message) && message.length) {
            return typeof message[0] === 'string' ? message[0] : `${field}: ${message[0]}`;
        }
        if (typeof message === 'string') {
            return message;
        }
    }

    return 'Request failed';
}

async function requestJson(url, options = {}) {
    const defaultHeaders = {
        'Accept': 'application/json',
        'X-CSRFToken': getCookie('csrftoken')
    };

    const requestOptions = { ...options };
    if (requestOptions.body && !(requestOptions.body instanceof FormData)) {
        defaultHeaders['Content-Type'] = 'application/json';
        requestOptions.body = JSON.stringify(requestOptions.body);
    }

    let response;
    try {
        response = await fetch(url, {
            ...requestOptions,
            headers: {
                ...defaultHeaders,
                ...(requestOptions.headers || {})
            }
        });
    } catch (error) {
        throw new Error('Unable to reach the server. Check that the Django server is running.');
    }

    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
        const requestError = new Error(extractErrorMessage(payload));
        requestError.payload = payload;
        throw requestError;
    }

    return payload;
}

async function apiRequest(endpoint, options = {}) {
    return requestJson(`${API_BASE}${endpoint}`, options);
}

async function loginUser(username, password) {
    return apiRequest('/users/login/', {
        method: 'POST',
        body: { username, password }
    });
}

async function registerUser(userData) {
    return apiRequest('/users/', {
        method: 'POST',
        body: { role: 'candidate', ...userData }
    });
}

async function logout() {
    try {
        await apiRequest('/users/logout/', { method: 'POST' });
    } finally {
        localStorage.removeItem('user');
        window.location.href = '/';
    }
}

// Expose helpers for inline scripts rendered by Django templates.
window.apiRequest = apiRequest;
window.loginUser = loginUser;
window.registerUser = registerUser;
window.logout = logout;
window.extractErrorMessage = extractErrorMessage;
window.requestJson = requestJson;
