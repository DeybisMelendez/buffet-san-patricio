"""
Vistas de recursos estáticos dinámicos: favicon, iconos PWA y manifest.

El logotipo del negocio se configura en el panel del servidor
(`/server/business/`) y se almacena en MEDIA. Para que el favicon y los
iconos de la PWA reflejen siempre esa configuración, se sirven de forma
dinámica en lugar de usar archivos fijos en `static/`.

Cuando el negocio no tiene logotipo configurado se recurre al archivo
`static/logo.png` que viene por defecto en el proyecto.
"""

import mimetypes

from django.contrib.staticfiles import finders
from django.http import HttpResponse, JsonResponse
from django.urls import reverse

from billing.models import BusinessProfile

# Tamaños declarados en el manifest de la PWA.
PWA_ICON_SIZES = (192, 512)

# Tiempo de caché de los iconos (1 hora). Evita recargar el logo en cada
# navegación sin dejar el favicon obsolido por mucho tiempo.
CACHE_MAX_AGE = 3600


def _get_business_profile():
    """Obtiene el perfil del negocio, tolerando errores de base de datos."""
    try:
        return BusinessProfile.get_solo()
    except Exception:
        return None


def _image_response(content, content_type):
    """Construye la respuesta HTTP con la imagen y su caché."""
    response = HttpResponse(content, content_type=content_type)
    response["Cache-Control"] = f"public, max-age={CACHE_MAX_AGE}"
    return response


def _get_logo_response():
    """
    Devuelve la respuesta con el logotipo configurado.

    Si el negocio no tiene logotipo, se sirve el archivo `static/logo.png`
    que trae el proyecto por defecto.
    """
    profile = _get_business_profile()

    if profile is not None and profile.logo:
        try:
            logo = profile.logo
            content_type = mimetypes.guess_type(logo.name)[0] or "image/png"
            logo.open("rb")
            content_type = getattr(logo.file, "content_type", None) or content_type
            return _image_response(logo.read(), content_type)
        except (OSError, ValueError):
            pass

    # Respaldo: logotipo por defecto del proyecto.
    default_logo = finders.find("logo.png")
    if default_logo:
        try:
            with open(default_logo, "rb") as logo_file:
                return _image_response(logo_file.read(), "image/png")
        except OSError:
            pass

    # Si tampoco existe el archivo estático, se devuelve un PNG vacío
    # para no romper el renderizado de la página.
    return _image_response(b"", "image/png")


def favicon(request):
    """Sirve el favicon del negocio configurado en el panel del servidor."""
    return _get_logo_response()


def pwa_icon(request, size):
    """
    Sirve un icono de la PWA usando el logotipo del negocio.

    El parametro `size` se usa para la URL y las declaraciones `sizes` del
    manifest. El navegador escala la imagen si es necesario.
    """
    return _get_logo_response()


def pwa_manifest(request):
    """Genera el manifest.json de la PWA con los datos del negocio."""
    profile = _get_business_profile()
    name = (profile.name if profile and profile.name else "") or "Sistema POS"
    short_name = name[:12] if len(name) > 12 else name

    manifest = {
        "name": name,
        "short_name": short_name,
        "description": f"Sistema de punto de venta para {name}",
        "start_url": "/",
        "display": "standalone",
        "theme_color": "#fdfdfd",
        "background_color": "#fdfdfd",
        "orientation": "landscape",
        "icons": [
            {
                "src": reverse("pwa_icon", args=[size]),
                "sizes": f"{size}x{size}",
                "type": "image/png",
                "purpose": "any maskable",
            }
            for size in PWA_ICON_SIZES
        ],
    }

    return JsonResponse(manifest, json_dumps_params={"ensure_ascii": False})
