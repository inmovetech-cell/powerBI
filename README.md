# PowerBI + Genesys Cloud Data Integration

Integración de datos entre **Genesys Cloud** y **Microsoft Power BI** para análisis de contact center, métricas de agentes, conversaciones, colas y calidad de servicio.

---

## 📋 Descripción

Este repositorio proporciona todas las herramientas necesarias para extraer, transformar y visualizar datos de **Genesys Cloud** en **Power BI**. Incluye:

- 🐍 **Conector Python** para la API de Genesys Cloud (REST + OAuth 2.0)
- 🔄 **Scripts Power Query (M)** para conexión directa desde Power BI
- 📊 **Transformaciones de datos** listas para uso en modelos Power BI
- ⚙️ **Configuración modular** por entorno (dev / staging / prod)

---

## 🏗️ Estructura del Proyecto

```
powerBI/
├── src/
│   ├── genesys_cloud_connector.py   # Cliente autenticado para la API de Genesys Cloud
│   ├── data_transformer.py          # Transformaciones y normalización de datos
│   └── __init__.py
├── powerquery/
│   ├── analytics_conversations.m    # Consultas de conversaciones (Power Query)
│   ├── queue_observations.m         # Observaciones de colas en tiempo real
│   ├── agent_performance.m          # Métricas de rendimiento de agentes
│   └── README.md
├── config/
│   ├── config.example.json          # Plantilla de configuración
│   └── README.md
├── examples/
│   ├── extract_conversations.py     # Ejemplo: extracción de conversaciones
│   ├── extract_agent_metrics.py     # Ejemplo: métricas de agentes
│   └── extract_queue_stats.py       # Ejemplo: estadísticas de colas
├── docs/
│   └── setup_powerbi.md             # Guía de configuración en Power BI Desktop
├── requirements.txt
└── README.md
```

---

## 🚀 Instalación

### Requisitos previos

- Python 3.8+
- Power BI Desktop (para los scripts Power Query)
- Credenciales OAuth 2.0 de Genesys Cloud (Client ID + Client Secret)

### 1. Clonar el repositorio

```bash
git clone https://github.com/inmovetech-cell/powerBI.git
cd powerBI
```

### 2. Instalar dependencias Python

```bash
pip install -r requirements.txt
```

### 3. Configurar credenciales

Copiar y editar el archivo de configuración de ejemplo:

```bash
cp config/config.example.json config/config.json
# Editar config/config.json con tus credenciales de Genesys Cloud
```

---

## ⚙️ Configuración de Genesys Cloud

### Crear un cliente OAuth 2.0

1. Ir a **Admin → Integrations → OAuth** en Genesys Cloud
2. Crear un nuevo cliente con **Grant Type: Client Credentials**
3. Asignar los siguientes permisos (roles):
   - `analytics:conversationDetail:view`
   - `analytics:queueObservation:view`
   - `analytics:agentStatus:view`
   - `routing:queue:view`
   - `users:user:view`
4. Copiar el **Client ID** y **Client Secret**

---

## 🔌 Uso del Conector Python

```python
from src.genesys_cloud_connector import GenesysCloudConnector
from src.data_transformer import DataTransformer
from datetime import datetime, timedelta

# Inicializar conector
connector = GenesysCloudConnector(
    client_id="TU_CLIENT_ID",
    client_secret="TU_CLIENT_SECRET",
    region="mypurecloud.com"  # ej: mypurecloud.com, mypurecloud.com.au, mypurecloud.de
)

# Extraer conversaciones de las últimas 24 horas
end_time = datetime.utcnow()
start_time = end_time - timedelta(hours=24)

conversations = connector.get_conversation_details(
    start_time=start_time,
    end_time=end_time
)

# Transformar para Power BI
transformer = DataTransformer()
df_conversations = transformer.flatten_conversations(conversations)

# Exportar a CSV para importar en Power BI
df_conversations.to_csv("conversations.csv", index=False, encoding="utf-8-sig")
print(f"✅ {len(df_conversations)} conversaciones exportadas.")
```

---

## 📊 Scripts Power Query (M)

Los archivos en la carpeta `powerquery/` contienen código **M Language** listo para pegarse directamente en el **Editor Avanzado** de Power BI Desktop.

Ver [powerquery/README.md](powerquery/README.md) para instrucciones detalladas.

---

## 📖 Documentación

- [Guía de configuración en Power BI](docs/setup_powerbi.md)
- [Referencia de la API de Genesys Cloud](https://developer.genesys.cloud/devapps/api-explorer)

---

## 🌍 Regiones de Genesys Cloud

| Región | Base URL |
|--------|----------|
| US East (Virginia) | `mypurecloud.com` |
| US West (Oregon) | `usw2.pure.cloud` |
| Canada | `cac1.pure.cloud` |
| EU (Ireland) | `mypurecloud.ie` |
| EU (Frankfurt) | `mypurecloud.de` |
| Asia Pacific (Sydney) | `mypurecloud.com.au` |
| Asia Pacific (Tokyo) | `apne1.pure.cloud` |
| Latin America (São Paulo) | `sae1.pure.cloud` |

---

## 📄 Licencia

MIT License — ver archivo `LICENSE` para más detalles.
