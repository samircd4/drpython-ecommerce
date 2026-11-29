import axios from 'axios';
import { appConfig } from '../config/appConfig';

const BASE_URL = appConfig.apiBaseUrl;

// AuthProvider listens for this and clears the session, which shows the login page
export const SESSION_EXPIRED_EVENT = 'auth:session-expired';

const api = axios.create({
    baseURL: BASE_URL,
});

// Interceptor to add JWT to every request
api.interceptors.request.use(
    (config) => {
        const token = localStorage.getItem('access_token');
        if (token) {
            config.headers.Authorization = `Bearer ${token}`;
        }
        return config;
    },
    (error) => Promise.reject(error)
);

// One refresh at a time: parallel 401s (dashboard polls, page loads) wait for the same request
let refreshPromise = null;

const refreshAccessToken = () => {
    if (!refreshPromise) {
        const refreshToken = localStorage.getItem('refresh_token');
        refreshPromise = (refreshToken
            ? axios.post(`${BASE_URL}/auth/refresh/`, { refresh: refreshToken })
            : Promise.reject(new Error('No refresh token'))
        )
            .then((response) => {
                const newToken = response.data.access;
                localStorage.setItem('access_token', newToken);
                if (response.data.refresh) localStorage.setItem('refresh_token', response.data.refresh);
                return newToken;
            })
            .finally(() => { refreshPromise = null; });
    }
    return refreshPromise;
};

// Interceptor to handle token refresh on 401
api.interceptors.response.use(
    (response) => response,
    async (error) => {
        const originalRequest = error.config;
        const isAuthCall = originalRequest?.url?.includes('/auth/login') || originalRequest?.url?.includes('/auth/google');
        if (error.response?.status === 401 && originalRequest && !originalRequest._retry && !isAuthCall) {
            originalRequest._retry = true;
            try {
                const newToken = await refreshAccessToken();
                originalRequest.headers.Authorization = `Bearer ${newToken}`;
                return api(originalRequest);
            } catch {
                // Refresh token expired or revoked: end the session so the login page shows
                localStorage.removeItem('access_token');
                localStorage.removeItem('refresh_token');
                window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
            }
        }
        return Promise.reject(error);
    }
);

export default api;
