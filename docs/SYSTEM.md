# Sistema Asados Km9

Sistema de gestión integral para el restaurante **Asados Km9**, diseñado para manejar mesas, comandas, inventario, facturación y reportes de ventas.

---

## Descripción General

**Asados Km9** es un sistema de punto de venta (POS) especializado para restaurantes tipo buffet. Maneja múltiples áreas de producción (cocina, bar, cafetería), control de inventario basado en recetas, y genera reportes detallados de ventas.

### Características Principales

- **Gestión de mesas y comandas** en tiempo real
- **Recetas por producto** con control automático de inventario
- **Múltiples áreas de despacho** (cocina, bar, cafetería)
- **Facturación** con múltiples métodos de pago
- **Arqueo de caja** por turno
- **Reportes de ventas** por producto y período
- **Control de inventario** con movimientos de entrada/salida
- **Sistema de permisos** por roles (Servicio, Supervisor, Administrador, Cocinero, Cajero)

---

## Arquitectura del Sistema

### Stack Tecnológico

| Componente | Tecnología |
|------------|------------|
| Framework | Django 5.2.7 |
| Base de datos | SQLite |
| Frontend | HTML + JavaScript vanilla |
| CSS | Bootstrap 5 (CDN, solo clases) |
| Iconos | Google Material Icons (CDN) |
| Tablas | GridJS |
| Lenguaje | Python 3.12+ |
| Localización | Español (Nicaragua) |

### Estructura del Proyecto

```
buffet-san-patricio/
├── core/                 # Configuración de Django
│   ├── settings.py       # Configuración principal
│   ├── urls.py          # URLs del proyecto
│   ├── wsgi.py          # Punto de entrada WSGI
│   └── asgi.py          # Punto de entrada ASGI
├── orders/               # App principal de órdenes
│   ├── models.py         # ~380 líneas, 17 modelos
│   ├── views.py          # ~3100 líneas de vistas
│   ├── urls.py           # URLs de la app
│   ├── forms.py          # Formularios
│   └── admin.py         # Configuración admin
├── users/                # App de usuarios y permisos
│   ├── models.py        # Modelos de usuario
│   ├── views.py         # Vistas de autenticación
│   ├── permissions.py   # Definición de roles y permisos
│   └── utils.py         # Utilidades de verificación
├── templates/            # Templates HTML
│   ├── layout.html      # Template base
│   ├── dashboard.html   # Panel principal
│   ├── pos/             # Módulo POS (mesas, comandas)
│   ├── menu/            # Gestión de productos
│   ├── inventory/       # Inventario
│   ├── invoices/        # Facturación
│   ├── cash/            # Arqueo de caja
│   ├── reports/         # Reportes
│   └── settings/        # Configuración
├── static/               # Archivos estáticos
│   ├── js/              # JavaScript vanilla
│   │   ├── global.js    # Utilidades de la app
│   │   ├── common.js    # Helpers comunes
│   │   └── grid-utils.js # Utilities de GridJS
│   └── (sin css custom/) # No hay CSS personalizado
├── docs/                 # Documentación
├── db.sqlite3            # Base de datos
├── requirements.txt      # Dependencias
└── manage.py             # Utilidad Django
```

### Configuración de Entorno

El sistema usa un archivo `.secret` para cargar variables de entorno:

| Variable | Descripción | Valor por defecto |
|----------|-------------|-------------------|
| `DJANGO_SECRET_KEY` | Clave secreta de Django | (generada automáticamente) |
| `DJANGO_DEBUG` | Modo debug (`True`/`False`) | `False` |
| `DJANGO_ALLOWED_HOSTS` | Hosts permitidos (producción) | `localhost,127.0.0.1` |

---

## Módulos del Sistema

### 1. POS - Mesas y Comandas

Gestión de mesas del restaurante y creación/edición de comandas.

**URLs principales:**
- `/pos/` - Lista de mesas con totales pendientes
- `/pos/table/<id>/` - Órdenes activas de una mesa
- `/pos/table/<id>/new/` - Crear nueva orden
- `/pos/order/<id>/` - Detalle de una orden
- `/pos/order/<id>/edit/` - Editar orden
- `/pos/order/<id>/print/` - Imprimir comanda

**Funcionalidades:**
- Crear órdenes seleccionando productos y cantidades
- Ver órdenes pendientes por mesa
- Marcar órdenes como pagadas
- Editar mesa o usuario asignado a una orden
- Impresión de comandas para cocina

**Flujo de trabajo:**
1. El servicio selecciona una mesa vacía
2. Crea una nueva orden agregando productos
3. La cocina ve las comandas y prepara los pedidos
4. Al finalizar, el cajero genera la factura y cobra

---

### 2. Menú - Productos, Categorías y Áreas

Gestión del catálogo de productos y su organización.

**URLs principales:**
- `/menu/products/` - Lista de productos
- `/menu/products/new/` - Crear producto
- `/menu/products/<id>/edit/` - Editar producto
- `/menu/products/<id>/recipes/` - Gestionar receta del producto
- `/menu/categories/` - Lista de categorías
- `/menu/dispatch-areas/` - Lista de áreas de despacho

**Modelos:**

#### ProductCategory
Categorías para agrupar productos (ej: Entradas, Principales, Bebidas, Postres).

#### DispatchArea
Áreas donde se preparan los productos (ej: Cocina, Bar, Cafetería, Parrilla).

#### Product
- `name`: Nombre del producto
- `category`: Categoría a la que pertenece
- `dispatch_area`: Área donde se prepara
- `price`: Precio de venta

**Recetas (ProductIngredient)**
Cada producto tiene una receta que define qué ingredientes necesita y en qué cantidad. Estas recetas se usan para descontar automáticamente del inventario al crear una orden.

---

### 3. Inventario - Ingredientes y Movimientos

Control de stock de ingredientes con registro de movimientos.

**URLs principales:**
- `/inventory/ingredients/` - Lista de ingredientes
- `/inventory/ingredients/new/` - Crear ingrediente
- `/inventory/ingredients/<id>/edit/` - Editar ingrediente
- `/inventory/adjust/` - Ajuste de inventario físico
- `/inventory/purchases/` - Lista de compras
- `/inventory/purchases/create/` - Registrar compras
- `/inventory/purchases/<id>/edit/` - Editar solo los costos unitarios de una compra (la cantidad no cambia)
- `/inventory/warehouses/` - Lista de bodegas
- `/inventory/recipes/` - Recetas de conversión
- `/inventory/convert/` - Conversor de alimentos

**Modelos:**

#### Ingredient
- `name`: Nombre del ingrediente
- `stock_quantity`: Cantidad actual en stock
- `unit`: Unidad de medida (oz, lb, g, kg, ml, l, und)
- `warehouse`: Bodega donde se almacena

#### Warehouse
Bodegas o ubicaciones de almacenamiento (ej: Principal, Secundario).

#### IngredientMovement
Registro de movimientos de inventario:
- `ingredient`: Ingrediente afectado
- `quantity`: Cantidad (positiva = ingreso, negativa = salida)
- `reason`: Motivo del movimiento
- `user`: Usuario que realizó el movimiento
- `created_at`: Fecha y hora

**Costo en compras:**
El interruptor global `BusinessProfile.purchase_require_cost` (en `/server/business/`) controla si las compras piden precio unitario. Si está desactivado, las compras registran los ingredientes con costo 0 y no muestran el campo de precio. Si está activado, el costo unitario debe ser mayor a cero. El costo de una compra ya registrada se puede corregir desde "Editar precios" sin modificar cantidades ni inventario.

**Tipos de movimientos:**
1. **Compra de ingredientes**: Registrar ingresos por compras
2. **Ajuste de inventario**: Corrección física del stock
3. **Uso en comandas**: Descontaje automático por recetas (al crear OrderItem)

---

### 4. Facturación

Generación de facturas para las órdenes pagadas.

**URLs principales:**
- `/invoices/` - Lista de facturas
- `/pos/table/<id>/invoice/` - Generar factura para una mesa
- `/invoices/<id>/print/` - Imprimir factura

**Modelo:**

#### Invoice
- `invoice_number`: Número secuencial único
- `table`: Mesa asociada (opcional)
- `user`: Usuario que creó la orden
- `cashier`: Cajero que facturó
- `subtotal`: Subtotal antes de impuestos
- `total`: Total a pagar
- `payment_type`: Método de pago
- `amount_received`: Monto recibido en efectivo, siempre expresado en C$
- `received_currency`: Moneda recibida (`NIO` o `USD`)
- `received_foreign_amount`: Monto original en US$ cuando se paga en dólares
- `exchange_rate`: Tipo de cambio usado (C$ por US$)
- `payment_date`: Fecha de pago
- `is_active`: Si la factura está activa

**Pagos en dólares:** en el cobro en efectivo se puede elegir US$; el tipo de
cambio es fijo y se toma de `BusinessProfile.exchange_rate`, configurable solo
en `/server/business/`. El sistema convierte el monto a C$ y calcula el vuelto
en córdobas; la venta y el arqueo siguen contabilizándose en C$. El detalle y el
cierre del turno muestran un resumen de los dólares recibidos y el vuelto
entregado para el conteo físico de caja.

**Métodos de pago:**
| Valor | Descripción |
|-------|-------------|
| `EFECTIVO` | Pago en efectivo (C$ o US$) |
| `TARJETA` | Tarjeta (crédito o débito) |
| `TARJETA_CREDITO` | Tarjeta de crédito (histórico) |
| `TARJETA_DEBITO` | Tarjeta de débito |
| `TRANSFERENCIA` | Transferencia bancaria |
| `OTRO` | Otro método |
| `PENDIENTE` | Pago pendiente |

---

### 5. Arqueo de Caja

Control de turnos de caja y cuadre diario.

**URLs principales:**
- `/cash/` - Lista de arqueos
- `/cash/open/` - Abrir turno
- `/cash/<id>/` - Ver detalle del turno
- `/cash/<id>/close/` - Cerrar turno

**Modelo:**

#### CashRegister
- `user`: Cajero responsable
- `date`: Fecha del turno
- `opening_amount`: Monto de apertura
- `closing_amount`: Monto de cierre (al cerrar)
- `total_sales`: Total de ventas del turno
- `total_contado`: Ventas al contado
- `total_tarjeta_credito`: Ventas con tarjeta crédito
- `total_tarjeta_debito`: Ventas con tarjeta débito
- `total_transferencia`: Ventas por transferencia
- `total_otros`: Ventas con otros métodos
- `total_pendiente`: Ventas pendientes
- `closing_time`: Hora de cierre
- `notes`: Notas adicionales

**Flujo de trabajo:**
1. El cajero abre su turno indicando el monto de apertura
2. Durante el turno, cada venta acumula según su método de pago
3. Al finalizar, el cajero cierra el turno indicando el monto en caja
4. El sistema calcula si hay diferencia (sobra/falta)

---

### 6. Reportes

Módulo de generación de reportes y exportaciones.

**URLs principales:**
- `/reports/` - Panel de reportes
- `/reports/inventory/` - Saldo de inventario
- `/reports/movements/` - Movimientos de inventario
- `/reports/sales-by-product/` - Ventas por producto
- `/orders/daily/` - Ventas del día
- `/orders/report/` - Comandas por período

**Tipos de reportes:**
1. **Saldo de inventario**: Stock actual de todos los ingredientes
2. **Movimientos de inventario**: Historial de entradas y salidas
3. **Ventas por producto**: Totales vendidos por producto en un período
4. **Ventas del día**: Resumen de ventas diarias
5. **Comandas**: Detalle de todas las comandas en un período

**Exportaciones:**
Todos los reportes supportan exportación a CSV.

---

### 7. Dashboard

Panel principal que muestra información relevante según el rol del usuario.

**URL:** `/dashboard/`

**Datos mostrados:**
- Ventas del día (total y por área de despacho)
- Gráfico de ventas últimos 7 días
- Ingredientes con stock bajo
- Órdenes pendientes por mesa

---

### 8. Gestión de Mesas

CRUD completo de mesas del restaurante.

**URLs principales:**
- `/menu/tables/` - Lista de mesas
- `/menu/tables/new/` - Crear mesa
- `/menu/tables/<id>/edit/` - Editar mesa
- `/menu/tables/<id>/delete/` - Eliminar mesa
- `/menu/tables/<id>/restore/` - Restaurar mesa

---

### 9. Recetas de Conversión (FoodRecipe)

Recetas para convertir ingredientes (ej: preparar masa desde harina y huevos).

**URLs principales:**
- `/inventory/recipes/` - Lista de recetas
- `/inventory/recipes/new/` - Crear receta
- `/inventory/recipes/<id>/edit/` - Editar receta
- `/inventory/convert/` - Conversor de alimentos (calculadora)

**Modelos:**

#### FoodRecipe
- `name`: Nombre de la receta
- `description`: Descripción
- `is_active`: Si está activa
- `created_at`: Fecha de creación

#### FoodRecipeItem
- `recipe`: Receta a la que pertenece
- `ingredient`: Ingrediente
- `quantity`: Cantidad
- `is_input`: Si es entrada (True) o salida (False)

### 10. Panel de Administración del Servidor

Módulo para el administrador del servidor: configura la identidad del negocio que
opera el sistema, los datos del emisor de las facturas de servicio y administra el
cobro mensual a un **único cliente**.

**Acceso:** exclusivamente superusuarios (`user.is_superuser`).

> El superusuario principal es `admin` con contraseña `1234`. **No se debe
> eliminar ni desactivar**, es el único acceso al panel. Detalles y comandos
> de verificación en [ADMIN_ACCESS.md](ADMIN_ACCESS.md).

**URLs principales:**
- `/server/` - Panel principal con indicadores
- `/server/business/` - Información del negocio (POS)
- `/server/issuer/` - Emisor, cliente único, cobro mensual y cuentas bancarias
- `/server/invoices/` - Facturas de servicio
- `/server/invoices/generate/` - Generar la factura mensual
- `/server/invoices/<numero>/pdf/` - Descargar el PDF

> Las URLs de las facturas de servicio usan el **número de factura** (el mismo
> que se muestra en pantalla), no el PK interno. Así el identificador visible y
> el de la URL coinciden. Si la factura no existe o fue eliminada, la vista
> registra un mensaje y redirige a `/server/invoices/` en lugar de mostrar un
> 404 con detalle técnico.

**Modelos:**

#### BusinessProfile (singleton)
Identidad del negocio que usa el POS. Reemplaza a los datos antes hardcodeados en
`core/config.py` y se usa en comandas, tickets de factura y arqueos de caja.
- `name`, `logo`, `ruc`, `address`, `phone`, `email`, `slogan`
- `exchange_rate`: tipo de cambio C$ por US$
- `purchase_require_cost`: si las compras piden costo unitario (por defecto `True`)

#### IssuerProfile (singleton)
Contiene toda la configuración de facturación en una sola pantalla:
- **Emisor:** `name`, `logo`, `ruc`, `address`, `phone`, `email`, `slogan`
- **Facturación:** `currency_code` (moneda, por defecto `NIO`), `invoice_prefix`
  (prefijo del número), `payment_days` (duración del periodo de servicio, por
  defecto 30 días) y `notice_days` (días de aviso antes del vencimiento, por
  defecto 5)
- **Notas:** `default_notes`, impresas en cada factura
- **Cliente único:** `client_name`, `client_contact_name`, `client_ruc`,
  `client_address`, `client_phone`, `client_email`
- **Cobro mensual:** `system_name` (sistema facturado), `service_description`
  (base de la línea de la factura) y `monthly_amount`

Métodos útiles:
- `get_due_date(period_end)`: fecha de vencimiento (es el fin del periodo contratado)
- `get_service_line(period_start, period_end)`: descripción de la línea de servicio
- `next_period(reference_date)`: siguiente periodo a facturar, de `payment_days` días
  (inclusivos)
- `find_existing_period_invoice(period_start, period_end)`: factura vigente que ya
  cubre el periodo (evita duplicados)

#### BankAccount
Cuentas donde el emisor recibe los pagos. Se imprimen en las notas del PDF.
- `bank_name`, `account_holder`, `account_number`
- `account_type`: BANCO, LAFISE, BILLETERA, OTRO
- `sort_order`, `is_active`

#### BillingInvoice
Factura de servicio.
- `number`: Número único consecutivo (se asigna automáticamente)
- `issue_date`, `due_date`
- `period_start`, `period_end`: Periodo facturado (`payment_days` días inclusivos).
  El `due_date` coincide con `period_end`: la factura vence al finalizar el
  periodo contratado.
- `subtotal`, `total`
- `status`: PENDIENTE, PAGADA, ANULADA
- `paid_at`, `notes`, `created_by`

#### BillingInvoiceItem
- `invoice`, `description`, `quantity`, `rate`, `amount`

**Generación del PDF:**
Se usa **WeasyPrint** para convertir `templates/billing/pdf/invoice_pdf.html` en un
PDF A4 descargable. El logotipo se incrusta como *data URI* en base64 para que
WeasyPrint lo resuelva sin depender del sistema de archivos.

**Ciclo de cobro (`payment_days` días):**
1. `period_start` = último `period_end` + 1 día (o hoy si no hay facturas previas)
2. `period_end` = `period_start` + `payment_days` - 1 días (periodo inclusivo)
3. Vencimiento (`due_date`) = `period_end`, es decir, al finalizar el periodo
   contratado
4. No se generan duplicados para el mismo periodo

**Aviso de pago (pop up recordatorio):**

Cuando existe una factura `PENDIENTE` por vencer o vencida, se muestra un pop up a
**todos los usuarios autenticados** en cada carga de página.

- **Implementación**: `billing/context_processors.py` (context processor
  `billing_notices`) inyecta `billing_notices`, `billing_notice_total` y
  `billing_currency_code` en todas las plantillas. El modal se incluye desde
  `templates/layout.html` mediante `templates/includes/_billing_notice_modal.html`.
- **Estados**: `BillingInvoice.notice_state` devuelve `VENCIDA` (la fecha de
  vencimiento ya pasó), `POR_VENCER` (faltan `notice_days` días o menos para que
  **inicie** el periodo facturado, o el periodo ya inició y aún no vence) o
  `None` (no requiere aviso).
- **Ventana de aviso**: `BillingInvoice.pending_payment_notices()` devuelve las
  facturas pendientes con `period_start <= hoy + notice_days`. Los `notice_days`
  cuentan desde el **inicio del periodo** (`period_start`), no desde el
  vencimiento: controlan cuándo comienza el recordatorio, no cuándo vence la
  factura. Las facturas antiguas sin periodo usan `due_date` como referencia.
  Ejemplo: periodo del 1 al 30 de diciembre con `notice_days = 5` → el aviso
  comienza el 26 de noviembre.
- **Repetición**: `static/js/global.js` (`initBillingNotice`) guarda en
  `localStorage` la firma del aviso (`numero:ESTADO,...`). El pop up no vuelve a
  mostrarse mientras la firma no cambie (por ejemplo, al marcar una factura como
  pagada).
- **No bloquea**: el aviso es puramente informativo. El usuario puede cerrarlo y
  seguir usando el sistema con normalidad. El texto visible al usuario final no
  menciona ninguna medida de bloqueo.

### 11. Favicon, Iconos PWA y Manifest

El favicon del navegador, los iconos de la PWA y el `manifest.json` se generan
dinámicamente para que reflejen siempre el logotipo configurado en el panel del
servidor.

**URLs principales:**
- `/favicon.ico` - Favicon con el logo del negocio
- `/icons/icon-<size>.png` - Icono PWA con el logo del negocio (192, 512)
- `/manifest.json` - Manifest de la PWA

**Implementación:** `orders/icons.py` contiene las tres vistas.

- **Fuente del logo**: `BusinessProfile.logo`, configurado en
  `/server/business/` (Información del Negocio).
- **Respaldo**: si el negocio no tiene logotipo, se sirve `static/logo.png`
  (el archivo que trae el proyecto por defecto).
- **Lectura directa del disco**: las vistas leen el archivo de MEDIA con
  `FieldFile.open()`, por lo que funcionan tanto en desarrollo como en
  producción (donde Django no sirve los archivos de MEDIA).
- **Caché**: las respuestas de imagen incluyen `Cache-Control: public, max-age=3600`.
- **Manifest**: se arma en `pwa_manifest()` con el nombre del negocio. El
  `short_name` se recorta a 12 caracteres, que es el límite que imponen los
  navegadores para el nombre corto de una PWA.

**Uso en las plantillas:**
```html
<link rel="manifest" href="{% url 'pwa_manifest' %}" />
<link rel="icon" href="{% url 'favicon' %}" sizes="any" type="image/png">
<link rel="apple-touch-icon" href="{% url 'pwa_icon' 180 %}">
```

**Identidad del negocio:** el `title` por defecto de las páginas y el pie de
página (`templates/includes/_footer.html`) usan `{{ company.name }}` con
`"Asados Km9"` como valor de respaldo. La variable `company` la inyecta el
context processor `orders.context_processors.company_info`.

---

## Modelos de Datos

### Modelo Entidad-Relación Simplificado

```
┌─────────────┐       ┌─────────────────┐
│   Table     │       │ ProductCategory │
└──────┬──────┘       └────────┬────────┘
       │                       │
       │    ┌─────────────────┘
       │    │
       ▼    ▼
┌──────────────────────────────────┐
│           Order                  │
│  (table, user, is_paid, created)│
└──────┬───────────────────┬───────┘
       │                   │
       ▼                   ▼
┌─────────────┐   ┌─────────────────┐
│  OrderItem  │   │     Invoice     │
│ (order,     │   │(table, cashier, │
│  product,   │   │ payment_type)   │
│  quantity)  │   └────────┬────────┘
└──────┬──────┘          │
       │                 │
       ▼                 ▼
┌─────────────┐   ┌─────────────────┐
│   Product   │   │   InvoiceItem    │
│ (name,      │   │ (invoice,       │
│  category,  │   │  product, qty)  │
│  price)     │   └─────────────────┘
└──────┬──────┘
       │
       ▼
┌─────────────────────┐
│ ProductIngredient    │
│ (product, ingredient│
│  quantity)          │
└──────┬──────────────┘
       │
       ▼
┌─────────────┐   ┌──────────────────┐
│ Ingredient  │◄──│IngredientMovement│
│ (stock_qty, │   │ (quantity, reason│
│  unit)      │   │  user, created)  │
└─────────────┘   └──────────────────┘
```

### Resumen de Modelos

| Modelo | Descripción | Soft Delete |
|--------|-------------|------------|
| `Table` | Mesas del restaurante | Sí |
| `ProductCategory` | Categorías de productos | Sí |
| `DispatchArea` | Áreas de despacho | Sí |
| `Warehouse` | Bodegas de almacenamiento | Sí |
| `Product` | Productos del menú | Sí |
| `Ingredient` | Ingredientes del inventario | Sí |
| `ProductIngredient` | Recetas (relación producto-ingrediente) | No |
| `FoodRecipe` | Recetas de conversión | Sí |
| `FoodRecipeItem` | Ingredientes de receta de conversión | No |
| `IngredientMovement` | Movimientos de inventario | No |
| `Order` | Órdenes/Comandas | No |
| `OrderItem` | Items de una orden | No |
| `Invoice` | Facturas | No |
| `InvoiceItem` | Items de una factura | No |
| `CashRegister` | Arqueos de caja | No |
| `Company` | Datos de la empresa | No |
| `BusinessProfile` | Identidad del negocio (POS) | No |
| `IssuerProfile` | Datos del emisor, cliente único y cobro mensual | No |
| `BankAccount` | Cuentas bancarias del emisor | No |
| `BillingInvoice` | Facturas de servicio | No |
| `BillingInvoiceItem` | Líneas de la factura de servicio | No |

---

## Sistema de Soft Delete

Los modelos principales heredan de `SoftDeleteModel` para permitir eliminación suave:

### Estructura

```python
class SoftDeleteModel(models.Model):
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = SoftDeleteManager()      # Excluye eliminados
    all_objects = AllObjectsManager() # Incluye todos
```

### Uso

- **Consultas normales**: Usar `Model.objects.all()` - excluye eliminados
- **Ver todos (incluyendo eliminados)**: Usar `Model.all_objects.all()`
- **Eliminar**: `model.soft_delete()` - marca como eliminado
- **Restaurar**: `model.restore()` - deshace eliminación

### Modelos con Soft Delete

`Table`, `ProductCategory`, `DispatchArea`, `Warehouse`, `Product`, `Ingredient`, `FoodRecipe`

Los nombres de `Table`, `ProductCategory`, `DispatchArea`, `Warehouse`, `Ingredient`, `FoodRecipe` y `Supplier` son únicos solo entre registros activos (`is_deleted=False`), por lo que se puede reutilizar el nombre de un registro eliminado.

---

## Sistema de Permisos

### Grupos de Usuarios

El sistema define 5 grupos con permisos preestablecidos. Cada grupo tiene una descripción intuitiva y permisos específicos. Al ejecutar `migrate`, los roles y grupos por defecto faltantes se crean automáticamente sin sobrescribir los existentes. El comando `create_groups --with-roles` sigue disponible para resincronizarlos manualmente.

| Grupo | Descripción | Permisos principales |
|-------|-------------|----------------------|
| **Servicio** | Meseros y personal de piso. Encargados de tomar pedidos y gestionar órdenes de los clientes en las mesas. | Crear/ver órdenes, ver productos, ver menú |
| **Cocinero** | Personal de cocina. Puede ver las órdenes pendientes y usar el conversor de alimentos para calcular recetas. | Ver órdenes, ver productos, gestionar recetas de conversión |
| **Cajero** | Personal de caja. Encargado de cobrar a los clientes, generar facturas y gestionar el arqueo de caja diario. | Facturación, arqueo de caja, crear órdenes |
| **Supervisor** | Encargados de turno. Tienen acceso a inventario, reportes y movimientos de caja para supervisar operaciones. | Inventario completo, reportes, arqueo de caja |
| **Administrador** | Gerencia con acceso completo al sistema. Puede gestionar usuarios, permisos, productos, inventario y configuración. | Acceso total a todos los módulos |

### Permisos por Grupo

#### Servicio
- **Ver mesas**: Ver lista de mesas y su estado (ocupada/disponible)
- **Ver productos/categorías/áreas**: Navegar el menú por categorías
- **Crear órdenes**: Registrar pedidos de los clientes en cada mesa
- **Editar órdenes**: Modificar órdenes pendientes (agregar/quitar productos)
- **Ver órdenes**: Ver comandas pendientes y su historial

#### Cocinero
- **Ver mesas y órdenes**: Ver qué preparar y para qué mesa
- **Ver productos**: Consultar el catálogo de productos
- **Ver ingredientes**: Ver stock disponible de insumos
- **Ver recetas de conversión**: Consultar cómo preparar ingredientes
- **Gestionar recetas de conversión**: Crear/editar recetas de conversión

#### Cajero
- **Ver mesas y órdenes**: Identificar qué mesa cobrar antes de facturar
- **Crear órdenes**: Tomar pedidos directos de clientes
- **Marcar órdenes como pagadas**: Cerrar la cuenta de una mesa
- **Crear facturas**: Generar facturas para las órdenes pagadas
- **Ver facturas**: Ver historial de facturas
- **Abrir turno de caja**: Iniciar jornada con monto de apertura
- **Cerrar turno de caja**: Finalizar jornada y cuadrar caja
- **Registrar movimientos de inventario**: Registrar ingresos de ingredientes

#### Supervisor
- **Todo lo de Cajero**
- **Gestionar inventario**: Ver, crear, editar ingredientes
- **Registrar movimientos**: Registrar entradas/salidas de inventario
- **Ver reportes**: Ventas, inventario, comandas

#### Administrador
- **Acceso completo** a todas las funcionalidades
- **Gestionar usuarios y grupos**: Crear, editar, eliminar usuarios y roles
- **Gestionar menú**: Productos, categorías, áreas de despacho
- **Gestionar inventario**: Ingredientes, bodegas, recetas de conversión
- **Gestionar caja**: Arqueos de caja
- **Configurar empresa**: Datos de la empresa para facturas

### Catálogo Completo de Permisos

Los permisos están organizados por módulo y incluyen:

#### 📋 Mesas
| Permiso | Nombre | Descripción |
|---------|--------|-------------|
| `view_table` | Ver Mesas | Ver lista de mesas con estado (ocupada/disponible) |
| `add_table` | Crear Mesas | Agregar nuevas mesas al restaurante |
| `change_table` | Editar Mesas | Modificar datos de una mesa |
| `delete_table` | Eliminar Mesas | Eliminar una mesa (soft delete) |

#### 🍽️ Menú (Productos y Categorías)
| Permiso | Nombre | Descripción |
|---------|--------|-------------|
| `view_product` | Ver Productos | Ver catálogo con precios |
| `add_product` | Crear Productos | Agregar nuevos platos/bebidas |
| `change_product` | Editar Productos | Modificar productos existentes |
| `delete_product` | Eliminar Productos | Quitar producto del menú |
| `view_productcategory` | Ver Categorías | Ver categorías del menú |
| `add_productcategory` | Crear Categorías | Nueva categoría |
| `change_productcategory` | Editar Categorías | Modificar categoría |
| `delete_productcategory` | Eliminar Categorías | Eliminar categoría |
| `view_dispatcharea` | Ver Áreas de Despacho | Ver áreas de preparación |
| `add_dispatcharea` | Crear Áreas | Nueva área de trabajo |
| `change_dispatcharea` | Editar Áreas | Modificar área |
| `delete_dispatcharea` | Eliminar Áreas | Eliminar área |
| `view_productingredient` | Ver Recetas | Ver ingredientes de cada producto |
| `add_productingredient` | Crear Recetas | Definir ingredientes de un producto |
| `change_productingredient` | Editar Recetas | Modificar receta |
| `delete_productingredient` | Eliminar Recetas | Quitar ingrediente de receta |

#### 📦 Inventario
| Permiso | Nombre | Descripción |
|---------|--------|-------------|
| `view_ingredient` | Ver Ingredientes | Ver stock actual |
| `add_ingredient` | Crear Ingredientes | Agregar nuevo insumo |
| `change_ingredient` | Editar Ingredientes | Modificar ingrediente |
| `delete_ingredient` | Eliminar Ingredientes | Eliminar insumo |
| `view_warehouse` | Ver Bodegas | Ver ubicaciones de almacenamiento |
| `add_warehouse` | Crear Bodegas | Nueva bodega |
| `change_warehouse` | Editar Bodegas | Modificar bodega |
| `delete_warehouse` | Eliminar Bodegas | Eliminar bodega |
| `view_ingredientmovement` | Ver Movimientos | Ver historial de entradas/salidas |
| `add_ingredientmovement` | Registrar Movimientos | Registrar compras y ajustes |
| `change_ingredientmovement` | Editar Movimientos | Corregir movimiento |
| `delete_ingredientmovement` | Eliminar Movimientos | Eliminar movimiento |
| `view_foodrecipe` | Ver Recetas de Conversión | Ver conversiones de ingredientes |
| `add_foodrecipe` | Crear Recetas de Conversión | Crear fórmula de conversión |
| `change_foodrecipe` | Editar Recetas de Conversión | Modificar conversión |
| `delete_foodrecipe` | Eliminar Recetas de Conversión | Eliminar conversión |

#### 📝 Órdenes
| Permiso | Nombre | Descripción |
|---------|--------|-------------|
| `view_order` | Ver Órdenes | Ver órdenes pendientes e historial |
| `add_order` | Crear Órdenes | Nueva orden para mesa |
| `change_order` | Editar Órdenes | Modificar orden o marcar pagada |
| `delete_order` | Eliminar Órdenes | Eliminar orden (excepcional) |
| `view_orderitem` | Ver Items de Orden | Ver productos de cada orden |
| `add_orderitem` | Agregar Items | Agregar producto a orden |
| `change_orderitem` | Editar Items | Modificar item |
| `delete_orderitem` | Eliminar Items | Quitar producto de orden |

#### 🧾 Facturación
| Permiso | Nombre | Descripción |
|---------|--------|-------------|
| `view_invoice` | Ver Facturas | Ver historial de facturas |
| `add_invoice` | Crear Facturas | Generar factura para orden pagada |
| `change_invoice` | Editar Facturas | Modificar factura (no recomendado) |
| `delete_invoice` | Eliminar Facturas | Eliminar factura (no recomendado) |
| `view_invoiceitem` | Ver Items de Factura | Ver detalle de productos facturados |
| `add_invoiceitem` | Agregar Items a Factura | Añadir cargos adicionales |
| `change_invoiceitem` | Editar Items de Factura | Corregir producto |
| `delete_invoiceitem` | Eliminar Items de Factura | Quitar producto |

#### 💰 Caja
| Permiso | Nombre | Descripción |
|---------|--------|-------------|
| `view_cashregister` | Ver Arqueos | Ver historial de turnos |
| `add_cashregister` | Abrir Turno | Iniciar jornada con monto inicial |
| `change_cashregister` | Cerrar Turno | Finalizar jornada y cuadrar |
| `delete_cashregister` | Eliminar Arqueo | Eliminar registro (solo admin) |

#### 👥 Administración
| Permiso | Nombre | Descripción |
|---------|--------|-------------|
| `view_user` | Ver Usuarios | Ver lista de usuarios |
| `add_user` | Crear Usuarios | Dar de alta empleados |
| `change_user` | Editar Usuarios | Modificar datos o contraseñas |
| `delete_user` | Eliminar Usuarios | Eliminar usuario |
| `view_group` | Ver Grupos | Ver grupos de permisos |
| `add_group` | Crear Grupos | Crear nuevo rol |
| `change_group` | Editar Grupos | Modificar permisos de rol |
| `delete_group` | Eliminar Grupos | Eliminar rol |

### Referencia Rápida de Permisos por Rol

```
ROL              | MESAS | MENÚ | INVENTARIO | ÓRDENES | FACTURAS | CAJA  | ADMIN
-----------------|-------|------|-----------|---------|----------|-------|------
Servicio         | V     | V    | V         | A,C,E,V | -        | -     | -
Cocinero         | V     | V    | V         | V       | -        | -     | -
Cajero           | V     | V    | VM        | A,C,E,V | AV       | AVCE  | -
Supervisor       | V     | V    | AVCE      | AVCE,V  | AV       | AVCE  | -
Administrador    | AVCE  | AVCE | AVCE      | AVCE    | AVCE     | AVCE  | AVCE

V = Ver, A = Agregar, C = Crear, E = Editar, D = Eliminar, M = Movimientos
```

---

## API Endpoints

El sistema expone endpoints JSON para consumo por GridJS y otras herramientas.

### Endpoints de Listado

| Endpoint | Descripción |
|----------|-------------|
| `/api/ingredients/` | Lista de ingredientes |
| `/api/products/` | Lista de productos |
| `/api/categories/` | Lista de categorías |
| `/api/dispatch-areas/` | Lista de áreas de despacho |
| `/api/tables/` | Lista de mesas |
| `/api/warehouses/` | Lista de bodegas |
| `/api/orders/` | Lista de órdenes |
| `/api/invoices/` | Lista de facturas |
| `/api/movements/` | Movimientos de inventario |
| `/api/inventory/` | Inventario con paginación |
| `/api/sales-by-product/` | Ventas por producto con paginación |
| `/api/orders-report/` | Reporte de órdenes con paginación |
| `/api/sales-today/` | Ventas del día actual |
| `/api/cash/status/` | Estado de caja actual |
| `/api/server/invoices/` | Facturas de servicio con paginación |

### Formato de Respuesta

Los endpoints con paginación retornan:

```json
{
  "count": 150,
  "next": "http://localhost:8000/api/endpoint/?page=2&limit=10",
  "previous": null,
  "results": [
    { "id": 1, "campo1": "valor1", "campo2": "valor2" }
  ]
}
```

### Parámetros de Query

| Parámetro | Descripción |
|-----------|-------------|
| `page` | Número de página (empezando en 1) |
| `limit` | Registros por página (máximo 200) |
| `search` | Término de búsqueda |
| `sort` | Campo y dirección (`campo,asc` o `campo,desc`) |
| `start` | Fecha/hora de inicio (formato: `YYYY-MM-DDTHH:MM`) |
| `end` | Fecha/hora de fin (formato: `YYYY-MM-DDTHH:MM`) |

---

## Guía de Desarrollo

### Convenciones de Código

1. **Idioma del código**: Todos los identificadores en inglés
2. **Idioma de documentación**: Español
3. **Idioma de interfaz**: Español (Nicaragua)
4. **Strings**: Usar comillas dobles (`"`)
5. **Imports**: Agrupar (stdlib, third-party, local) con blank lines
6. **JavaScript**: Puro vanilla JS, sin frameworks

### Patrones de Vistas

```python
@login_required
@user_passes_test(has_valid_role)
def mi_vista(request):
    """Descripción de la vista en español."""
    # Lógica de negocio
    return render(request, "ruta/template.html", context)
```

### Patrones de Modelos

```python
class MiModelo(SoftDeleteModel):
    name = models.CharField(max_length=255, verbose_name="Nombre")

    class Meta:
        verbose_name = "Modelo"
        verbose_name_plural = "Modelos"

    def __str__(self):
        return self.name

    def un_metodo(self):
        """Descripción del método."""
        pass
```

### Formularios y Validación

- Usar `transaction.atomic` para operaciones que deben ser atómicas
- Usar `messages` de Django para feedback al usuario
- Usar `get_object_or_404` para obtener objetos
- Validar datos en el backend (nunca confiar en el frontend)

---

## Flujos de Trabajo Comunes

### Crear una Nueva Orden

1. Ir a `/pos/` y seleccionar una mesa
2. Clic en "Nueva Orden"
3. Seleccionar productos y cantidades
4. Confirmar creación
5. La orden aparece en la lista de pendientes

### Registrar Compra de Ingredientes

1. Ir a Inventario > Compras
2. Ingresar cantidades compradas por ingrediente
3. Confirmar registro
4. Los ingredientes suman al stock

### Facturar una Mesa

1. Ir a la lista de mesas (`/pos/`)
2. Seleccionar mesa con órdenes pendientes
3. Clic en "Facturar"
4. Elegir método de pago
5. Confirmar (marca órdenes como pagadas y suma al arqueo)

### Cerrar un Turno de Caja

1. Ir a Caja > Arqueo de Caja
2. Seleccionar turno activo
3. Clic en "Cerrar Turno"
4. Ingresar monto en caja al cerrar
5. El sistema muestra diferencia (sobra/falta)

### Usar el Conversor de Alimentos

1. Ir a Inventario > Conversor
2. Seleccionar una receta de conversión
3. Ingresar factor de multiplicación
4. Ver consumo de ingredientes y producción resultante

---

## Configuración

### Empresa

El sistema permite configurar los datos de la empresa (visible en facturas):

- Nombre de la empresa
- RUC
- Dirección
- Teléfono
- Correo electrónico
- Logo
- Eslogan

**URL:** `/empresa/configuracion/` o `/settings/company/`

---

## Mantenimiento

### Comandos de Gestión

```bash
# Servidor de desarrollo
python manage.py runserver

# Aplicar migraciones
python manage.py migrate

# Crear migraciones
python manage.py makemigrations

# Shell de Django
python manage.py shell

# Recolectar archivos estáticos
python manage.py collectstatic
```

### Respaldo de Base de Datos

El archivo `db.sqlite3` contiene todos los datos. Respaldar regularmente.

Para reiniciar la base desde cero con los datos maestros iniciales, ver
[RESET_DB.md](RESET_DB.md).

### Usuario Administrador

El usuario `admin` es el superusuario principal del sistema y el único acceso
al panel de administración del servidor (`/server/`). Contraseña: `1234`.

**No eliminar ni desactivar este usuario.** Si se cambia o se pierde, se
restablece con:

```bash
python manage.py shell -c "
from django.contrib.auth.models import User
u = User.objects.get(username='admin')
u.set_password('1234')
u.save()
"
```

Ver [ADMIN_ACCESS.md](ADMIN_ACCESS.md) para el detalle completo.

---

## Glosario

| Término | Descripción |
|---------|-------------|
| **Comanda** | Orden de un cliente con productos solicitados |
| **Mesa** | Mesa física del restaurante |
| **Área de despacho** | Sección donde se prepara un producto (cocina, bar) |
| **Receta** | Lista de ingredientes y cantidades para un producto |
| **Receta de conversión** | Fórmula para convertir ingredientes (ej: masa desde harina) |
| **Movimiento** | Entrada o salida de un ingrediente |
| **Factura** | Documento legal de una venta |
| **Arqueo de caja** | Control de efectivo por turno |
| **POS** | Point of Sale - Sistema de punto de venta |
| **Soft delete** | Eliminación lógica (marca como eliminado sin borrar) |
| **GridJS** | Librería para tablas interactivas con búsqueda/paginación |

---

## Recursos

- [AGENTS.md](../AGENTS.md) - Referencia rápida para agentes
- [GRIDJS.md](./GRIDJS.md) - Guía de GridJS para tablas
- [BOOTSTRAP.md](./BOOTSTRAP.md) - Guía de estilos Bootstrap
- [FRONTEND.md](./FRONTEND.md) - Directrices frontend
- [Django Docs](https://docs.djangoproject.com/en/5.2/)
- [Bootstrap 5](https://getbootstrap.com/docs/5.3/)
- [GridJS](https://gridjs.io/)
- [Material Icons](https://fonts.google.com/icons)

---

_Last updated: 2026-04-26_