"""
Modelos del panel de administración del servidor.

Permite:
- Configurar la información del negocio que usa el sistema (POS).
- Configurar los datos del emisor de las facturas de servicio y sus cuentas bancarias.
- Configurar el único cliente al que se factura y emitir las facturas mensuales.
"""

from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.db import IntegrityError, models, transaction
from django.utils import timezone


class SingletonModel(models.Model):
    """Modelo que admite una única instancia (perfil único)."""

    CACHE_TIMEOUT = 300

    class Meta:
        abstract = True

    @classmethod
    def _cache_key(cls):
        return f"singleton:{cls.__name__}:1"

    @classmethod
    def get_solo(cls):
        """Obtiene (o crea) la única instancia del perfil, usando caché."""
        key = cls._cache_key()
        obj = cache.get(key)
        if obj is None:
            obj, _created = cls.objects.get_or_create(pk=1)
            cache.set(key, obj, cls.CACHE_TIMEOUT)
        return obj

    def save(self, *args, **kwargs):
        # Fuerza que siempre exista una sola fila en la tabla.
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(self._cache_key())

    def delete(self, *args, **kwargs):
        result = super().delete(*args, **kwargs)
        cache.delete(self._cache_key())
        return result


class BusinessProfile(SingletonModel):
    """
    Identidad del negocio que opera el sistema (restaurante, hotel, etc).

    Sustituye a los datos antes hardcodeados en core/config.py y se usa en
    las comandas, tickets de factura y arqueos de caja.
    """

    name = models.CharField(max_length=255, verbose_name="Nombre")
    logo = models.ImageField(
        upload_to="business_logos/",
        null=True,
        blank=True,
        verbose_name="Logotipo",
    )
    ruc = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="RUC / Identificación",
    )
    address = models.TextField(blank=True, default="", verbose_name="Dirección")
    phone = models.CharField(
        max_length=64, blank=True, default="", verbose_name="Teléfono"
    )
    email = models.EmailField(blank=True, default="", verbose_name="Correo electrónico")
    slogan = models.CharField(
        max_length=255, blank=True, default="", verbose_name="Eslogan"
    )
    exchange_rate = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        default=Decimal("0"),
        verbose_name="Tipo de cambio (C$ por US$)",
    )
    purchase_require_cost = models.BooleanField(
        default=True,
        verbose_name="Solicitar costo en compras",
        help_text="Si está desactivado, las compras no pedirán precio unitario.",
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Actualizado")

    class Meta:
        verbose_name = "Perfil del Negocio"
        verbose_name_plural = "Perfil del Negocio"

    def __str__(self):
        return self.name or "Perfil del negocio"


class IssuerProfile(SingletonModel):
    """
    Datos del emisor de las facturas de servicio (quien cobra al cliente).

    Aquí viven el logotipo, los datos fiscales, la moneda, la numeración, el
    plazo de pago, los datos del único cliente al que se le factura y la
    configuración del cobro mensual.
    """

    name = models.CharField(max_length=255, verbose_name="Nombre")
    logo = models.ImageField(
        upload_to="issuer_logos/",
        null=True,
        blank=True,
        verbose_name="Logotipo",
    )
    ruc = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="RUC / Identificación",
    )
    address = models.TextField(blank=True, default="", verbose_name="Dirección")
    phone = models.CharField(
        max_length=64, blank=True, default="", verbose_name="Teléfono"
    )
    email = models.EmailField(blank=True, default="", verbose_name="Correo electrónico")
    slogan = models.CharField(
        max_length=255, blank=True, default="", verbose_name="Eslogan"
    )
    currency_code = models.CharField(
        max_length=8, default="NIO", verbose_name="Código de moneda"
    )
    invoice_prefix = models.CharField(
        max_length=8,
        blank=True,
        default="",
        verbose_name="Prefijo de factura",
        help_text="Texto que precede al número. Ejemplo: 'FV-'.",
    )
    payment_days = models.PositiveIntegerField(
        default=30,
        verbose_name="Días del periodo",
        help_text=(
            "Duración en días del periodo de servicio contratado. "
            "La factura vence al finalizar el periodo."
        ),
    )
    notice_days = models.PositiveIntegerField(
        default=5,
        verbose_name="Días de aviso",
        help_text=(
            "Días antes del inicio del periodo en que se comienza a recordar el pago."
        ),
    )
    default_notes = models.TextField(
        blank=True,
        default="",
        verbose_name="Notas por defecto",
        help_text="Texto que se imprime en las notas de cada factura.",
    )
    # ==========================
    # 👤 CLIENTE ÚNICO
    # ==========================
    client_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="Cliente",
        help_text="Empresa a la que se le factura el mantenimiento del sistema.",
    )
    client_contact_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="Persona de contacto",
    )
    client_ruc = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="RUC del cliente",
    )
    client_address = models.TextField(
        blank=True, default="", verbose_name="Dirección del cliente"
    )
    client_phone = models.CharField(
        max_length=64, blank=True, default="", verbose_name="Teléfono del cliente"
    )
    client_email = models.EmailField(
        blank=True, default="", verbose_name="Correo del cliente"
    )
    # ==========================
    # 💰 COBRO MENSUAL
    # ==========================
    system_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="Sistema facturado",
        help_text="Nombre del sistema del cliente. Ejemplo: 'Buffet San Patricio'.",
    )
    service_description = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="Descripción del servicio",
        help_text="Texto base de la línea de la factura. Ejemplo: 'Mantenimiento Sistema'.",
    )
    monthly_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        verbose_name="Monto mensual",
    )
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Actualizado")

    class Meta:
        verbose_name = "Perfil del Emisor"
        verbose_name_plural = "Perfil del Emisor"

    def __str__(self):
        return self.name or "Perfil del emisor"

    def get_due_date(self, period_end):
        """La factura vence al finalizar el periodo contratado."""
        return period_end

    def get_notice_start(self, reference_date):
        """Fecha en que comienza el aviso previo al periodo facturado."""
        return reference_date - timedelta(days=self.notice_days)

    def get_service_line(self, period_start, period_end):
        """Construye la descripción de la línea de servicio del periodo."""
        base = self.service_description.strip() or "Mantenimiento"
        # Evita duplicar el nombre del sistema si ya viene en la descripción.
        if self.system_name and self.system_name not in base:
            base = f"{base} {self.system_name}"
        start = period_start.strftime("%d/%m/%y")
        end = period_end.strftime("%d/%m/%y")
        return f"{base} del {start} al {end}"

    def next_period(self, reference_date):
        """Calcula el siguiente periodo de servicio a facturar."""
        last = (
            BillingInvoice.objects.exclude(period_start__isnull=True)
            .exclude(period_end__isnull=True)
            .order_by("-period_end")
            .first()
        )
        if last and last.period_end:
            period_start = last.period_end + timedelta(days=1)
        else:
            period_start = reference_date
        period_end = period_start + timedelta(days=self.payment_days - 1)
        return period_start, period_end

    def find_existing_period_invoice(self, period_start, period_end):
        """Busca una factura vigente que ya cubra el periodo indicado."""
        return (
            BillingInvoice.objects.filter(
                period_start=period_start,
                period_end=period_end,
                status__in=["PENDIENTE", "PAGADA"],
            )
            .order_by("-number")
            .first()
        )


class BankAccount(models.Model):
    """Cuenta bancaria del emisor, se imprime en las notas de la factura."""

    ACCOUNT_TYPES = [
        ("BANCO", "Banco"),
        ("LAFISE", "LAFISE"),
        ("BILLETERA", "Billetera móvil"),
        ("OTRO", "Otro"),
    ]

    bank_name = models.CharField(max_length=255, verbose_name="Banco")
    account_holder = models.CharField(max_length=255, verbose_name="Titular")
    account_number = models.CharField(max_length=64, verbose_name="Número de cuenta")
    account_type = models.CharField(
        max_length=16,
        choices=ACCOUNT_TYPES,
        default="BANCO",
        verbose_name="Tipo de cuenta",
    )
    notes = models.CharField(
        max_length=255, blank=True, default="", verbose_name="Notas"
    )
    sort_order = models.PositiveIntegerField(default=0, verbose_name="Orden")
    is_active = models.BooleanField(default=True, verbose_name="Activa")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Cuenta Bancaria"
        verbose_name_plural = "Cuentas Bancarias"
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.bank_name} - {self.account_number}"


class BillingInvoice(models.Model):
    """Factura de servicio cobrada al cliente del administrador del servidor."""

    STATUS_CHOICES = [
        ("PENDIENTE", "Pendiente"),
        ("PAGADA", "Pagada"),
        ("ANULADA", "Anulada"),
    ]

    number = models.PositiveIntegerField(unique=True, verbose_name="Número")
    issue_date = models.DateField(verbose_name="Fecha de emisión")
    due_date = models.DateField(verbose_name="Fecha de vencimiento")
    period_start = models.DateField(null=True, blank=True, verbose_name="Periodo desde")
    period_end = models.DateField(null=True, blank=True, verbose_name="Periodo hasta")
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, verbose_name="Subtotal"
    )
    total = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, verbose_name="Total"
    )
    status = models.CharField(
        max_length=12,
        choices=STATUS_CHOICES,
        default="PENDIENTE",
        verbose_name="Estado",
    )
    paid_at = models.DateTimeField(null=True, blank=True, verbose_name="Pagada el")
    notes = models.TextField(blank=True, default="", verbose_name="Notas")
    created_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="billing_invoices_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Factura de Servicio"
        verbose_name_plural = "Facturas de Servicio"
        ordering = ["-number"]

    def __str__(self):
        return f"Factura #{self.number}"

    @classmethod
    def get_by_number(cls, number):
        """
        Obtiene una factura por su número visible (el que aparece en pantalla).

        Las URLs de facturación usan el número de factura y no el PK interno,
        para que el identificador que el usuario ve coincida con el de la URL.
        """
        return cls.objects.filter(number=number).first()

    def get_display_number(self, issuer=None):
        """Número de factura con el prefijo del emisor."""
        issuer = issuer or IssuerProfile.get_solo()
        return f"{issuer.invoice_prefix}{self.number}"

    @property
    def display_number(self):
        """Número de factura con el prefijo del emisor."""
        return self.get_display_number()

    @property
    def balance_due(self):
        """Saldo adeudado: el total si la factura está pendiente."""
        if self.status == "PENDIENTE":
            return self.total
        return Decimal("0.00")

    @property
    def is_overdue(self):
        """Indica si la factura pendiente ya pasó su fecha de vencimiento."""
        return self.status == "PENDIENTE" and self.due_date < timezone.localdate()

    @property
    def days_until_due(self):
        """Días restantes hasta el vencimiento (negativo si ya venció)."""
        return (self.due_date - timezone.localdate()).days

    @property
    def due_relative_text(self):
        """
        Texto relativo del vencimiento, listo para mostrar.

        Ejemplos: 'venció hace 2 días', 'vence hoy', 'faltan 3 días'.
        """
        days = self.days_until_due
        if days < 0:
            count = abs(days)
            return f"venció hace {count} día{'s' if count != 1 else ''}"
        if days == 0:
            return "vence hoy"
        return (
            f"faltan {days} día{'s' if days != 1 else ''}"
            if days != 1
            else "falta 1 día"
        )

    def get_notice_state(self, issuer=None, today=None):
        """
        Estado del aviso de pago: 'VENCIDA', 'POR_VENCER' o None.

        Una factura está 'POR_VENCER' cuando faltan `notice_days` días o menos
        para que inicie el periodo facturado (o cuando ya inició y aún no
        vence). Se considera 'VENCIDA' cuando la fecha de vencimiento ya pasó.
        """
        if self.status != "PENDIENTE":
            return None
        issuer = issuer or IssuerProfile.get_solo()
        today = today or timezone.localdate()
        if self.due_date < today:
            return "VENCIDA"
        # El aviso se mide desde el inicio del periodo. Las facturas antiguas
        # sin periodo (`period_start` nulo) usan la fecha de vencimiento.
        start = self.period_start or self.due_date
        days_until_start = (start - today).days
        if days_until_start <= issuer.notice_days:
            return "POR_VENCER"
        return None

    @property
    def notice_state(self):
        """Estado del aviso de pago usando la configuración actual."""
        return self.get_notice_state()

    @classmethod
    def pending_payment_notices(cls, today=None, issuer=None):
        """
        Facturas pendientes que requieren recordatorio de pago.

        Incluye las ya vencidas y las cuyo periodo inicia (o ya inició) dentro
        de la ventana de `notice_days` configurada en el emisor. Las facturas
        antiguas sin periodo usan la fecha de vencimiento como referencia.
        """
        today = today or timezone.localdate()
        issuer = issuer or IssuerProfile.get_solo()
        window = issuer.notice_days
        deadline = today + timedelta(days=window)
        return (
            cls.objects.filter(status="PENDIENTE")
            .filter(
                models.Q(period_start__isnull=False, period_start__lte=deadline)
                | models.Q(period_start__isnull=True, due_date__lte=deadline)
            )
            .order_by("due_date")
        )

    def get_items(self):
        return self.items.select_related(None).all()

    def recalculate_totals(self):
        """Recalcula subtotal y total a partir de las líneas de la factura."""
        subtotal = sum((item.amount for item in self.items.all()), Decimal("0.00"))
        self.subtotal = subtotal
        self.total = subtotal
        return subtotal

    def mark_paid(self, user=None, notes=""):
        """Marca la factura como pagada."""
        self.status = "PAGADA"
        self.paid_at = timezone.now()
        stamp = timezone.localtime(self.paid_at).strftime("%d/%m/%Y %H:%M")
        who = user.get_username() if user else "sistema"
        entry = f"Pagada el {stamp} - {who}"
        self.notes = f"{self.notes}\n{entry}".strip() if self.notes else entry
        self.save()

    def void(self, user=None, reason=""):
        """Anula la factura dejando constancia del motivo."""
        self.status = "ANULADA"
        stamp = timezone.localtime(timezone.now()).strftime("%d/%m/%Y %H:%M")
        who = user.get_username() if user else "sistema"
        entry = f"Anulada el {stamp} - {who}"
        if reason:
            entry = f"{entry} - Motivo: {reason}"
        self.notes = f"{self.notes}\n{entry}".strip() if self.notes else entry
        self.save()

    def save(self, *args, **kwargs):
        if self.number:
            return super().save(*args, **kwargs)

        # Asigna el siguiente número consecutivo reintentando ante colisiones.
        for _ in range(5):
            try:
                with transaction.atomic():
                    last = (
                        BillingInvoice.objects.order_by("-number")
                        .values_list("number", flat=True)
                        .first()
                    )
                    self.number = (last + 1) if last else 1
                    return super().save(*args, **kwargs)
            except IntegrityError:
                self.number = None
        raise IntegrityError("No se pudo asignar un número de factura único.")


class BillingInvoiceItem(models.Model):
    """Línea de detalle de una factura de servicio."""

    invoice = models.ForeignKey(
        BillingInvoice,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Factura",
    )
    description = models.CharField(max_length=500, verbose_name="Artículo")
    quantity = models.DecimalField(
        max_digits=12, decimal_places=2, default=1, verbose_name="Cantidad"
    )
    rate = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, verbose_name="Tasa"
    )
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, verbose_name="Importe"
    )

    class Meta:
        verbose_name = "Ítem de Factura"
        verbose_name_plural = "Ítems de Factura"
        ordering = ["id"]

    def save(self, *args, **kwargs):
        self.amount = self.quantity * self.rate
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.quantity} x {self.description}"
