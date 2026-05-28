# Almacén de Videojuegos Físico y Virtual — Microservicios

## 1. Descripción del proyecto

Sistema de gestión de un almacén de videojuegos (físicos y digitales) implementado con arquitectura de microservicios. Permite consultar catálogo, verificar stock, crear órdenes de compra, procesar pagos y registrar notificaciones, todo a través de un API Gateway unificado.

---

## 2. Arquitectura y patrones implementados

```
Cliente
  │
  ▼
[API Gateway :3000]  ← Patrón: API Gateway
  │
  ├─► [servicio-catalogo  :3001]  ← Patrón: Base de datos por servicio (catalogo.db)
  ├─► [servicio-inventario :3002]  ← Patrón: Base de datos por servicio + Degradación elegante
  ├─► [servicio-ordenes   :3003]  ← Patrón: Agregador + Saga
  ├─► [servicio-pagos     :3004]  ← Patrón: Base de datos por servicio
  └─► [servicio-notificaciones :3005]  ← Patrón: Health Check
```

### Patrones implementados

| Patrón | Descripción | Dónde |
|--------|-------------|-------|
| **API Gateway** | Punto de entrada único para todos los clientes. Enruta peticiones, agrega headers de trazabilidad (`X-Gateway`, `X-Request-ID`) y retorna 503 si un servicio no responde en 5s | `api-gateway` |
| **Agregador** | El servicio de órdenes agrega datos de inventario, pagos y notificaciones en un único flujo de negocio coordinado | `servicio-ordenes` |
| **Base de datos por servicio** | Cada microservicio gestiona su propio SQLite independiente. Ningún servicio accede a la BD de otro | Todos los servicios |
| **Health Check** | Cada servicio expone `GET /health`. El gateway verifica el estado de todos en su propio health check | Todos los servicios |
| **Saga (coreografía secuencial)** | La creación de una orden sigue una saga: verificar stock → pagar → reducir stock → confirmar → notificar. Si falla cualquier paso, se compensa el estado de la orden | `servicio-ordenes` |

---

## 3. Requisitos previos

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) con Docker Compose v2
- Puertos libres: 3000, 3001, 3002, 3003, 3004, 3005

---

## 4. Instrucciones de ejecución

```bash
# 1. Clonar el repositorio
git clone <url-del-repositorio>
cd proyecto-microservicios

# 2. Copiar variables de entorno
cp .env.example .env

# 3. Construir y levantar todos los servicios
docker compose up --build

# 4. (En otra terminal) Verificar que todos estén en pie
curl http://localhost:3000/health

# 5. Detener los servicios
docker compose down

# 6. Detener y limpiar volúmenes (reinicia las bases de datos)
docker compose down -v
```

> Los servicios tardan ~10-15 segundos en estar listos la primera vez (descarga de imágenes base + instalación de dependencias pip).

---

## 5. Endpoints disponibles

| Método | Ruta (gateway) | Servicio interno | Descripción |
|--------|----------------|-----------------|-------------|
| GET | `/health` | api-gateway | Estado global del sistema |
| GET | `/api/catalogo/juegos` | catalogo:3001 | Listar todos los juegos |
| GET | `/api/catalogo/juegos/{id}` | catalogo:3001 | Detalle de un juego |
| POST | `/api/catalogo/juegos` | catalogo:3001 | Crear un juego |
| GET | `/api/inventario` | inventario:3002 | Listar todo el inventario |
| GET | `/api/inventario/{juego_id}` | inventario:3002 | Stock de un juego |
| POST | `/api/ordenes` | ordenes:3003 | Crear una orden (flujo completo) |
| GET | `/api/ordenes` | ordenes:3003 | Listar órdenes |
| GET | `/api/ordenes/{id}` | ordenes:3003 | Detalle de una orden |
| POST | `/api/pagos/procesar` | pagos:3004 | Procesar un pago directamente |
| GET | `/api/notificaciones` | notificaciones:3005 | Listar notificaciones del sistema |

---

## 6. Casos de uso del Proyecto 2

### CU-1: Consultar catálogo
```bash
curl http://localhost:3000/api/catalogo/juegos
curl http://localhost:3000/api/catalogo/juegos/1
```

### CU-2: Verificar stock
```bash
curl http://localhost:3000/api/inventario
curl http://localhost:3000/api/inventario/1
```

### CU-3: Crear orden exitosa
```bash
curl -X POST http://localhost:3000/api/ordenes \
  -H "Content-Type: application/json" \
  -d '{"juego_id":1,"cantidad":1,"cliente_id":"cliente-001","canal":"online","metodo_pago":"tarjeta","simular_fallo_pago":false}'
```

### CU-4: Añadir juego al catálogo
```bash
curl -X POST http://localhost:3000/api/catalogo/juegos \
  -H "Content-Type: application/json" \
  -d '{"titulo":"Cyberpunk 2077","consola":"PC","genero":"RPG","precio":39.99,"tipo":"digital"}'
```

### CU-5: Consultar notificaciones generadas
```bash
curl http://localhost:3005/notificaciones
```

---

## 7. Test del Mono — Simular fallos de pago

El campo `simular_fallo_pago: true` fuerza el rechazo del pago y activa la compensación de la Saga:

```bash
curl -X POST http://localhost:3000/api/ordenes \
  -H "Content-Type: application/json" \
  -d '{"juego_id":2,"cantidad":1,"cliente_id":"cliente-mono","canal":"online","metodo_pago":"tarjeta","simular_fallo_pago":true}'
```

**Comportamiento esperado:**
1. Se crea la orden en estado `pendiente`
2. Se verifica el stock (OK)
3. El pago es rechazado → HTTP 402
4. La orden queda en estado `fallida` con `error_detalle: "Pago rechazado por la entidad bancaria"`
5. Se envía notificación `pago_fallido` (fire-and-forget)

Verificar el estado final:
```bash
curl http://localhost:3000/api/ordenes   # ver la orden con estado "fallida"
curl http://localhost:3005/notificaciones  # ver la notificación pago_fallido
```

**Otros escenarios de fallo:**
```bash
# Orden para juego que no existe en inventario (stock = 0)
curl -X POST http://localhost:3000/api/ordenes \
  -d '{"juego_id":99,"cantidad":1,"cliente_id":"c1","canal":"online","metodo_pago":"efectivo","simular_fallo_pago":false}' \
  -H "Content-Type: application/json"

# Pago con monto inválido
curl -X POST http://localhost:3004/pagos/procesar \
  -d '{"orden_id":"test","monto":-10,"metodo_pago":"tarjeta","simular_fallo":false}' \
  -H "Content-Type: application/json"
```

---

## 8. Degradación elegante del inventario

El servicio de inventario implementa degradación elegante: si el catálogo no está disponible, retorna el stock igualmente.

**Pasos para probarlo:**

```bash
# 1. Levantar todo el sistema
docker compose up --build -d

# 2. Verificar que funciona con datos del catálogo
curl http://localhost:3002/inventario/1
# Respuesta incluye: "catalogo_disponible": true, "juego": {...}

# 3. Apagar el catálogo
docker compose stop servicio-catalogo

# 4. Volver a consultar inventario
curl http://localhost:3002/inventario/1
# Respuesta incluye: "catalogo_disponible": false, "nota": "Datos de catálogo no disponibles temporalmente"
# El stock sigue disponible aunque el catálogo esté caído

# 5. Restaurar el catálogo
docker compose start servicio-catalogo
```

---

## 9. Estructura del repositorio

```
proyecto-microservicios/
├── api-gateway/                  # Puerta de entrada, proxy y enrutamiento
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   └── routers/
│       └── proxy.py
├── servicio-catalogo/            # CRUD de videojuegos
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py
│   ├── database.py               # Seed automático con 5 juegos
│   ├── models.py
│   └── routers/
│       └── juegos.py
├── servicio-inventario/          # Control de stock físico y virtual
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py
│   ├── database.py               # Seed con stock inicial
│   ├── models.py
│   └── routers/
│       └── inventario.py
├── servicio-ordenes/             # Flujo Saga: stock → pago → confirmación
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   └── routers/
│       └── ordenes.py
├── servicio-pagos/               # Procesador de pagos con simulación de fallos
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   └── routers/
│       └── pagos.py
├── servicio-notificaciones/      # Registro en memoria + archivo de log
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   └── routers/
│       └── notificaciones.py
├── docker-compose.yml
├── .env.example
├── README.md
└── pruebas.postman_collection.json
```
