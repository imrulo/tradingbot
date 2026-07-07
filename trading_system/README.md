# Trading System

Sistema de trading modular, robusto y **educativo**, construido en Python paso a paso.

## ¿Qué es este proyecto?

`trading_system` es un proyecto que integra los bloques fundamentales de un
sistema de trading algorítmico:

- Obtención y almacenamiento de datos de mercado.
- Escaneo de activos en busca de oportunidades.
- Reglas de estrategia configurables.
- Backtesting para validar ideas con datos históricos.
- Alertas cuando se cumplen las condiciones definidas.

El proyecto está pensado para crecer de forma incremental, de manera que sirva
tanto como base para experimentar con estrategias reales como para **aprender**
buenas prácticas de ingeniería de software aplicadas al trading.

## Objetivo principal

Construir un sistema de trading **robusto y educativo**: código limpio, bien
organizado y fácil de mantener, que permita entender cada pieza del sistema a
medida que se construye, evitando cajas negras.

## Estructura de carpetas

```
trading_system/
├── config/      # Configuración de la aplicación (settings, parámetros, .env)
├── data/        # Descarga, almacenamiento y acceso a datos de mercado
├── scanner/     # Lógica para escanear/filtrar activos y detectar señales
├── backtest/    # Motor de backtesting y evaluación de estrategias
├── alerts/      # Envío y gestión de alertas (email, consola, etc.)
├── utils/       # Utilidades transversales (helpers, logging, fechas...)
├── rules/       # Reglas y condiciones de las estrategias de trading
├── .gitignore
├── requirements.txt
├── README.md
└── main.py      # Punto de entrada del sistema
```

| Carpeta     | Responsabilidad                                                             |
| ----------- | -------------------------------------------------------------------------- |
| `config/`   | Configuración externa y carga de variables de entorno.                      |
| `data/`     | Descarga y persistencia de datos de mercado (p. ej. vía `yfinance`).       |
| `scanner/`  | Escaneo de universos de activos y detección de candidatos/señales.         |
| `backtest/` | Simulación de estrategias sobre datos históricos y métricas de resultado.  |
| `alerts/`   | Generación y envío de alertas cuando se cumplen condiciones.                |
| `utils/`    | Funciones auxiliares reutilizables (logging, formato, tiempo, etc.).       |
| `rules/`    | Definición de reglas/estrategias (indicadores, condiciones de entrada/salida). |

## Instalación

Requisitos previos: **Python 3.10+**.

```bash
# 1. Clonar el repositorio y entrar en la carpeta del proyecto
cd trading_system

# 2. Crear y activar un entorno virtual
python3 -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate

# 3. Instalar las dependencias
pip install --upgrade pip
pip install -r requirements.txt
```

Crea un archivo `.env` en la raíz (no se versiona) para tu configuración local,
por ejemplo:

```env
# .env (ejemplo)
LOG_LEVEL=INFO
```

## Ejecución

```bash
python main.py
```

## Filosofía del proyecto

- **Código limpio y modular**: cada carpeta tiene una única responsabilidad y
  los módulos son pequeños, testeables y fáciles de leer.
- **Configuración externa**: los parámetros viven fuera del código (archivos de
  configuración y variables de entorno), nunca hardcodeados.
- **Logging claro**: uso de `loguru` para trazas legibles que faciliten
  depuración y seguimiento del comportamiento del sistema.
- **Fácil de extender y mantener**: añadir una nueva estrategia, fuente de datos
  o tipo de alerta debe ser sencillo y no romper el resto del sistema.
- **Enfoque educativo**: aprender mientras se construye. El objetivo no es solo
  que funcione, sino entender **por qué** funciona.

## Aviso

> Este es un proyecto **educativo y en construcción paso a paso**. No constituye
> asesoramiento financiero ni recomendación de inversión. Úsalo bajo tu propia
> responsabilidad.
