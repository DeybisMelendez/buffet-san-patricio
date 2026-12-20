# Reinicio de base de datos en el servidor

Procedimiento para dejar la base de datos vacía y cargar los datos maestros
iniciales (mesas, categorías, áreas, bodega, productos, ingredientes,
proveedores y configuración de negocio/emisor/cuenta bancaria/tipo de cambio).

El fixture `orders/fixtures/datos_iniciales.json` incluye:

- 7 mesas, 5 categorías, 1 área de despacho, 1 bodega y 1 proveedor.
- 31 productos y 24 ingredientes (stock en 0).
- Perfil del negocio, perfil del emisor y cuenta bancaria.
- **No** incluye usuarios, órdenes, facturas, caja, movimientos ni reportes.

> Las recetas de producto y de conversión no vienen en el fixture porque la base
> local no tiene ninguna cargada. El stock inicial queda en 0 hasta registrar
> compras o ajustes.

## Paso a paso

Ejecutar en el servidor, dentro de la carpeta del proyecto y con el servicio
detenido mientras se reemplaza la base.

### 1. Detener el servicio

```bash
cd /ruta/al/proyecto   # ajustar a la ruta real
systemctl list-units --type=service --state=running | grep -iE "buffet|django|gunicorn"
sudo systemctl stop <servicio>
```

Usar el nombre del servicio que corresponda al proyecto.

### 2. Respaldar la base y los archivos multimedia

```bash
ts=$(date +%Y%m%d-%H%M%S)
mkdir -p ~/respaldos
cp db.sqlite3 ~/respaldos/db-$ts.sqlite3
cp -r media ~/respaldos/media-$ts
```

No eliminar `media/`: allí están los logos e imágenes subidas.

### 3. Actualizar el código y activar el entorno virtual

```bash
git pull
source .venv/bin/activate
```

### 4. Retirar la base de datos actual

Ya quedó respaldada en el paso 2:

```bash
rm db.sqlite3
```

### 5. Crear el esquema y cargar los datos iniciales

```bash
python manage.py migrate
python manage.py loaddata datos_iniciales
```

`migrate` crea los grupos/roles por defecto (Servicio, Cocinero, Cajero,
Supervisor, Administrador) y luego `loaddata` aplica los valores locales de
negocio, emisor y cuenta bancaria.

### 6. Crear el superusuario administrador

```bash
python manage.py shell -c "
from django.contrib.auth.models import User
if not User.objects.filter(username='admin').exists():
    User.objects.create_superuser('admin', 'admin@example.com', '1234')
    print('admin creado')
else:
    print('admin ya existe')
"
```

En producción, cambiar la contraseña después del primer ingreso (ver
[ADMIN_ACCESS.md](ADMIN_ACCESS.md)).

### 7. Verificar antes de arrancar

```bash
python manage.py check
python manage.py shell -c "
from orders.models import Table, Product, Ingredient, ProductCategory, DispatchArea, Warehouse, Supplier
from billing.models import BusinessProfile, IssuerProfile, BankAccount
print('mesas', Table.objects.count(), 'productos', Product.objects.count(), 'ingredientes', Ingredient.objects.count())
print('categorias', ProductCategory.objects.count(), 'areas', DispatchArea.objects.count(), 'bodegas', Warehouse.objects.count(), 'proveedores', Supplier.objects.count())
print('tipo de cambio', BusinessProfile.objects.get(pk=1).exchange_rate)
print('cuentas', BankAccount.objects.count())
"
```

Resultado esperado: 7 mesas, 31 productos, 24 ingredientes, 5 categorías,
1 área, 1 bodega, 1 proveedor, tipo de cambio 36 y 1 cuenta bancaria.

### 8. Arrancar el servicio

```bash
sudo systemctl start <servicio>
sudo systemctl status <servicio>
```

### 9. Revisar en la aplicación

1. Entrar con `admin` en `/users/login/`.
2. Revisar `/server/business/` y `/server/issuer/` (tipo de cambio, emisor,
   cuenta bancaria y logo; si el logo no carga, subirlo de nuevo).
3. Abrir un turno de caja y hacer una factura de prueba.

## Si algo falla

Detener el servicio y restaurar el respaldo:

```bash
sudo systemctl stop <servicio>
cp ~/respaldos/db-$ts.sqlite3 db.sqlite3
sudo systemctl start <servicio>
```
