"""
Configuración por defecto del negocio.

Estos valores se usan como semilla del perfil del negocio (ver el modelo
`billing.BusinessProfile`) y como respaldo si el perfil aún no ha sido
configurado desde el panel de administración del servidor.
"""

DEFAULT_BUSINESS_INFO = {
    "name": "Asados Km9",
    "ruc": "001-180870-0062V",
    "address": "Km9 Carretera Nueva Leon, Asados Km9",
    "phone": "+505 7850 4931",
    "email": "info@asadoskm9.com",
    "slogan": "Tu mejor opción en asados",
}

# Alias conservado por compatibilidad con código existente.
BUSINESS_INFO = DEFAULT_BUSINESS_INFO
