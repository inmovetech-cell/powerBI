# Guía de Configuración en Power BI Desktop

Esta guía describe cómo conectar **Power BI Desktop** a **Genesys Cloud** utilizando los scripts Power Query (M) incluidos en este repositorio.

---

## Requisitos Previos

- **Power BI Desktop** (versión de diciembre 2023 o posterior)
- **Genesys Cloud** con acceso de administrador para crear credenciales OAuth 2.0
- Permisos de analíticas habilitados en la organización de Genesys Cloud

---

## 1. Crear Credenciales OAuth 2.0 en Genesys Cloud

1. Inicia sesión en **Genesys Cloud Admin**.
2. Ve a **Admin → Integrations → OAuth**.
3. Haz clic en **Add Client**.
4. Completa los campos:
   - **App Name**: `PowerBI Integration`
   - **Grant Types**: selecciona **Client Credentials**
   - **Roles**: asigna un rol con los siguientes permisos:
     - `analytics:conversationDetail:view`
     - `analytics:queueObservation:view`
     - `analytics:agentStatus:view`
     - `routing:queue:view`
     - `users:user:view`
5. Haz clic en **Save**.
6. Anota el **Client ID** y el **Client Secret** generados.

---

## 2. Importar un Script Power Query

1. Abre **Power BI Desktop**.
2. Haz clic en **Transform Data** (pestaña Home).
3. En el Editor de Power Query, haz clic en **New Source → Blank Query**.
4. Con la nueva consulta seleccionada, haz clic en **Advanced Editor**.
5. Borra el contenido existente y pega el contenido del archivo `.m` deseado (por ejemplo, `powerquery/analytics_conversations.m`).
6. Actualiza los valores de los parámetros en la sección `// 1. PARAMETERS`:

```m
ClientId     = "TU_CLIENT_ID",
ClientSecret = "TU_CLIENT_SECRET",
Region       = "mypurecloud.com",
StartDate    = "2024-01-01T00:00:00.000Z",
EndDate      = "2024-01-02T00:00:00.000Z",
```

7. Haz clic en **Done**.
8. Si aparece el aviso de **privacidad**, selecciona **Organizational** para ambas URLs.
9. Haz clic en **Close & Apply**.

---

## 3. Modelo de Datos Recomendado

Para un modelo Power BI completo de contact center, se recomienda incluir las siguientes tablas:

| Tabla | Script / Fuente | Actualización |
|-------|-----------------|---------------|
| `Conversations` | `analytics_conversations.m` | Diaria |
| `QueueAggregates` | (via Python export) | Diaria |
| `AgentAggregates` | `agent_performance.m` | Diaria |
| `QueueObservations` | `queue_observations.m` | Cada 15 min |
| `Queues` (dimensión) | (via Python export) | Semanal |
| `Agents` (dimensión) | (via Python export) | Semanal |
| `DateTable` | DAX / M calculado | Estático |

### Relaciones clave

```
Conversations[queue_id]        → Queues[queue_id]
Conversations[agent_id]        → Agents[user_id]
QueueAggregates[queue_id]      → Queues[queue_id]
AgentAggregates[user_id]       → Agents[user_id]
Conversations[conversation_start (date)] → DateTable[Date]
```

---

## 4. Medidas DAX Esenciales

Una vez cargados los datos, crea las siguientes medidas DAX en Power BI:

```dax
-- Total de conversaciones
Total Conversations =
    COUNTROWS(Conversations)

-- Tasa de abandono
Abandon Rate % =
    DIVIDE(
        COUNTROWS(FILTER(Conversations, Conversations[abandoned] = TRUE())),
        COUNTROWS(Conversations),
        0
    ) * 100

-- Tiempo medio de atención (segundos)
Avg Handle Time (s) =
    AVERAGE(Conversations[handle_time_seconds])

-- Tiempo medio de conversación (minutos)
Avg Talk Time (min) =
    DIVIDE(AVERAGE(Conversations[talk_time_seconds]), 60)

-- Nivel de servicio (% respondidas en < 20 segundos)
-- Requiere columna calculada: time_to_answer_seconds
Service Level % =
    DIVIDE(
        COUNTROWS(
            FILTER(
                Conversations,
                Conversations[answered] = TRUE() &&
                Conversations[time_to_answer_seconds] <= 20
            )
        ),
        COUNTROWS(FILTER(Conversations, Conversations[answered] = TRUE())),
        0
    ) * 100

-- Ocupación del agente (%)
Agent Occupancy % =
    DIVIDE(
        SUM(AgentAggregates[ttalk_seconds]) +
        SUM(AgentAggregates[tacw_seconds]),
        SUM(AgentAggregates[tagentroutingstatus_seconds]),
        0
    ) * 100
```

---

## 5. Visualizaciones Recomendadas

| Visualización | Métricas |
|---------------|----------|
| **Tarjetas KPI** | Conversaciones totales, Tasa de abandono, TMO, Nivel de servicio |
| **Gráfico de líneas** | Volumen de conversaciones por hora/día |
| **Gráfico de barras** | Llamadas por cola / agente |
| **Mapa de calor** | Volumen por día de semana y hora del día |
| **Tabla** | Detalle de agentes: conversaciones, TMO, ACW |
| **Medidor (Gauge)** | Nivel de servicio vs. objetivo |
| **Gráfico de áreas** | Colas en tiempo real: en espera, en atención |

---

## 6. Publicar en Power BI Service y Actualización Programada

1. En Power BI Desktop, haz clic en **Publish** (Home → Publish).
2. Selecciona tu espacio de trabajo en el servicio Power BI.
3. En el servicio, ve a **Datasets → Settings → Data Source Credentials**.
4. Configura las credenciales de las fuentes web.
5. En **Scheduled Refresh**, configura la frecuencia de actualización.

> **Nota:** Para el script de observaciones en tiempo real (`queue_observations.m`), configura la actualización cada **15 o 30 minutos** con Power BI Premium o Power BI Embedded.

---

## 7. Solución de Problemas Comunes

| Problema | Causa probable | Solución |
|----------|---------------|----------|
| `401 Unauthorized` | Credenciales incorrectas o expiradas | Verificar Client ID y Client Secret en Genesys Cloud |
| `403 Forbidden` | Permisos insuficientes | Revisar los roles asignados al cliente OAuth |
| `429 Too Many Requests` | Límite de tasa de la API | El conector ya implementa reintento automático; si persiste, reducir la frecuencia de actualización |
| Datos vacíos | Rango de fechas sin datos o filtros incorrectos | Verificar el intervalo de fechas y los IDs de cola/usuario |
| Error de privacidad en Power BI | Nivel de privacidad no configurado | Establecer nivel **Organizational** para las fuentes web |
