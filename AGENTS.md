# Buffet San Patricio - Instrucciones para agentes

## 1. Proyecto
Sistema de gestión para restaurante tipo buffet desarrollado con Django.

Funcionalidades:
- POS: mesas, órdenes y comandas.
- Menú: productos, categorías y recetas.
- Inventario: ingredientes, movimientos, compras y conversiones.
- Facturación y métodos de pago.
- Arqueo y cierre de caja.
- Reportes y dashboard.
- Administración del servidor y facturación de servicios.

## 2. Stack tecnológico
- Python 3.12+
- Django 5.2.7
- SQLite (db.sqlite3)
- HTML y JavaScript vanilla.
- Bootstrap 5, sin frameworks CSS adicionales.
- GridJS para tablas.
- SheetJS para exportaciones Excel.
- WeasyPrint para generación de PDF.
- Interfaz en español (Nicaragua).

## 3. Convenciones
- Código: inglés.
- Comentarios, docstrings y documentación: español.
- Interfaz: español.
- Clases: CamelCase.
- Funciones y variables: snake_case.
- Constantes: UPPER_SNAKE_CASE.
- Archivos JavaScript: kebab-case.
- Preferir comillas dobles.
- Seguir los patrones existentes.
- Priorizar soluciones simples y mantenibles.

## 4. Frontend
- Usar JavaScript vanilla.
- No introducir AlpineJS, jQuery ni frameworks sin autorización.
- Usar Bootstrap 5 mediante sus clases.
- Evitar CSS personalizado innecesario.
- Utilizar GridJS para tablas interactivas.
- Extender las plantillas desde layout.html.
- Respetar los bloques existentes de templates.
- Consultar docs/FRONTEND.md, docs/BOOTSTRAP.md y docs/GRIDJS.md.

## 5. Arquitectura y negocio
- Revisar la arquitectura existente antes de modificar modelos, vistas o servicios.
- Consultar docs/SYSTEM.md para comprender el sistema.
- Mantener la separación de responsabilidades entre aplicaciones.
- No modificar contratos de API o aliases de URLs sin revisar sus dependencias.
- Usar aliases de URL en inglés dentro del código.

### Inventario y recetas
- Las recetas relacionan productos con ingredientes.
- Las salidas de inventario deben conservar el signo negativo.
- Los ingresos deben conservar el signo positivo.
- Revisar los movimientos automáticos al modificar órdenes o recetas.
- Evitar movimientos duplicados de inventario.

### Facturación
- Respetar la consolidación de órdenes pendientes por mesa.
- Mantener coherencia entre facturas, pagos y órdenes.
- Verificar los métodos de pago existentes antes de modificarlos.

### Caja
- Respetar la lógica de apertura y cierre de turnos.
- Mantener el control por método de pago.
- Verificar los cálculos de diferencias de caja.

### Soft Delete
- Los modelos principales utilizan eliminación lógica.
- `objects` excluye registros eliminados.
- `all_objects` incluye registros eliminados.
- No sustituir un mecanismo por otro sin justificarlo.
- Preservar la posibilidad de restauración cuando corresponda.

### Permisos
- Respetar los grupos Servicio, Cocinero, Cajero, Supervisor y Administrador.
- Verificar autenticación y permisos en vistas y operaciones.
- Consultar users/permissions.py y users/utils.py antes de cambiar reglas de acceso.

### Administración del servidor
- El panel está restringido a superusuarios.
- No eliminar ni deshabilitar el acceso administrativo existente sin autorización.
- No incluir contraseñas ni credenciales en instrucciones, código o documentación.

## 6. JavaScript y funcionalidades existentes
- Revisar los helpers existentes antes de crear otros.
- Comprobar dependencias entre global.js, common.js, grid-utils.js y grid.js.
- Mantener compatibilidad con las funciones globales existentes.
- No duplicar funcionalidades ya implementadas.

## 7. Seguridad y datos
- No exponer credenciales ni información sensible.
- Validar los datos recibidos mediante POST y formularios.
- Utilizar transacciones cuando una operación modifique varias tablas.
- Revisar permisos antes de permitir operaciones sensibles.
- No eliminar datos reales ni modificar la base de datos sin autorización.

## 8. Calidad y verificación
- No escribir pruebas Python nuevas salvo solicitud expresa.
- Verificar manualmente las funcionalidades modificadas en el navegador.
- Ejecutar linting en los archivos modificados cuando las herramientas estén disponibles.
- Python: black, isort y flake8.
- HTML: djlint.
- No formatear todo el proyecto por cambios puntuales.
- Informar qué se verificó y qué quedó pendiente.

## 9. Documentación
Consultar según la tarea:
- docs/SYSTEM.md: arquitectura y funcionamiento general.
- docs/FRONTEND.md: frontend.
- docs/BOOTSTRAP.md: estilos.
- docs/GRIDJS.md: tablas.
- docs/ADMIN_ACCESS.md: acceso administrativo.

Actualizar la documentación afectada cuando se implementen cambios importantes.

## 10. Reglas para agentes
1. Inspeccionar antes de modificar.
2. Seguir los patrones existentes.
3. No asumir que la documentación está actualizada: contrastarla con el código.
4. Evitar cambios innecesarios.
5. No modificar credenciales ni datos de acceso.
6. Resumir los archivos modificados, decisiones y verificaciones al finalizar.
