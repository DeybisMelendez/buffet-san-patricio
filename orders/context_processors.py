from billing.models import BusinessProfile


def company_info(request):
    """Provee la información del negocio a todas las plantillas."""
    try:
        profile = BusinessProfile.get_solo()
    except Exception:
        return {"company": None}
    return {"company": profile}
