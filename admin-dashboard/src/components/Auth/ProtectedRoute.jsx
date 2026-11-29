import React, { useEffect } from 'react';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../../Context/AuthContext';
import toast from 'react-hot-toast';

const AccessDenied = () => {
    // Toast from an effect, not during render (render can run more than once)
    useEffect(() => {
        toast.error("Access Denied: You don't have permission to view this page.", {
            id: 'access-denied-toast',
            style: {
                background: '#1e0a0a',
                color: '#ff4d4d',
                border: '1px solid #3d1414',
            }
        });
    }, []);
    return <Navigate to="/dashboard" replace />;
};

/**
 * ProtectedRoute component to guard routes based on user role and permissions.
 */
const ProtectedRoute = ({ children, requiredPermission = null }) => {
    const { user, loading, hasPermission } = useAuth();

    if (loading) {
        return <div className="min-h-screen bg-[#071229] flex items-center justify-center text-blue-500 text-xl font-bold animate-pulse">Verifying Permissions...</div>;
    }

    if (!user) {
        return <Navigate to="/login" replace />;
    }

    if (requiredPermission && !hasPermission(requiredPermission)) {
        return <AccessDenied />;
    }

    return children;
};

export default ProtectedRoute;
