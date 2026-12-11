# Acceso del Administrador (Superusuario)

> **IMPORTANTE — NO ELIMINAR ESTE ARCHIVO.**
> Este documento registra las credenciales del superusuario principal del sistema.
> El usuario `admin` **debe existir y estar activo** para poder administrar el
> panel del servidor (`/server/`), que es el único punto de acceso a la
> configuración de facturación, usuarios y datos maestros.
> Si este usuario se elimina o se desactiva, el panel queda inaccesible y no
> hay forma de recuperarlo desde la interfaz.

---

## Credenciales

| Campo | Valor |
|-------|-------|
| **Usuario** | `admin` |
| **Contraseña** | `1234` |
| **Correo** | `admin@example.com` |
| **URL de acceso** | `/users/login/` |

El usuario `admin` es **superusuario** (`is_superuser = True`), por lo que tiene
acceso al panel de administración del servidor sin restricciones de permisos.

---

## Qué habilita este usuario

El panel del servidor (`/server/`) está restringido exclusivamente a
superusuarios mediante el decorador `superuser_required`:

| Vista | Función |
|-------|---------|
| `/server/` | Panel principal con indicadores de facturación |
| `/server/business/` | Información del negocio que opera el POS |
| `/server/issuer/` | Emisor, cliente único, cobro mensual y cuentas bancarias |
| `/server/invoices/` | Facturas de servicio (pagar, anular, eliminar, PDF) |
| `/server/invoices/generate/` | Generación de la factura mensual |

Además, `/admin/` (Django Admin) requiere `is_staff = True`, también presente en
este usuario.

### Aviso de pago en pantalla

Cuando hay una factura de servicio por vencer o vencida, aparece un pop up
recordatorio en todas las páginas del sistema, para todos los usuarios
autenticados. El aviso **no bloquea** el uso del sistema: es únicamente
informativo.

Solo el superusuario ve, en cada factura del aviso, el enlace **"Ver factura"**
que lleva al detalle en `/server/invoices/<id>/`. El resto de usuarios no
acceden a ese enlace porque no pueden ver el panel del servidor.

La decisión de bloquear el servicio, si corresponde, la toma el superusuario de
forma manual; esa medida no se menciona en el texto visible para el usuario.

---

## Verificación rápida

Para comprobar que el acceso sigue funcionando:

```bash
python manage.py shell -c "
from django.contrib.auth.models import User
u = User.objects.get(username='admin')
print('Existe:', User.objects.filter(username='admin').exists(), '| Activo:', u.is_active, '| Superusuario:', u.is_superuser)
print('Password 1234 valido:', u.check_password('1234'))
"
```

Salida esperada:

```
Existe: True | Activo: True | Superusuario: True
Password 1234 valido: True
```

---

## Restablecer la contraseña

Si la contraseña llegara a cambiarse por error, se restablece con:

```bash
python manage.py shell -c "
from django.contrib.auth.models import User
u = User.objects.get(username='admin')
u.set_password('1234')
u.save()
print('Password restablecida')
"
```

---

## Notas

- La contraseña `1234` es intencionalmente simple porque este es un entorno de
  desarrollo/demo. **En producción cámbiala** y actualiza esta tabla.
- La contraseña se almacena de forma hasheada en la base de datos (PBKDF2). El
  valor `1234` solo existe aquí, en texto plano, como referencia.
- Si se crea un superusuario nuevo con `createsuperuser`, la cuenta `admin`
  original debe conservarse como respaldo de recuperación.
