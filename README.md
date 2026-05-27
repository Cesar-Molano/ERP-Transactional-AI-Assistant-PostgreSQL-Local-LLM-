# ERP-Transactional-AI-Assistant-PostgreSQL-Local-LLM-
Este proyecto implementa un asistente inteligente capaz de interactuar con una base de datos relacional de un ERP de logística mediante lenguaje natural. 

# 🤖 ERP Transactional AI Assistant (PostgreSQL + Local LLM)

Este proyecto implementa un asistente inteligente capaz de interactuar con una base de datos relacional de un ERP de logística mediante lenguaje natural. Está diseñado bajo una arquitectura híbrida robusta que combina las capacidades cognitivas de un LLM local con el determinismo estricto de una Máquina de Estados para garantizar la integridad de los datos.

## 🚀 Características Principales
- Seguridad Transaccional: El LLM nunca genera código SQL directo (`INSERT`/`UPDATE`) para evitar inyecciones de código y escrituras erróneas. Actúa solo como un parser semántico.
- Máquina de Estados Guiada: El flujo de ingresos físicos cambia dinámicamente de estado en memoria (`ESPERANDO_PEDIDO` -> `ESPERANDO_GUIA` -> `DATOS`), solicitando datos faltantes al usuario si el LLM no logra extraerlos de la frase inicial.
- AI Local con Ollama: Utiliza un modelo personalizado optimizado para logística, logrando una latencia mínima y cero dependencias de APIs pagas externas.
- Tolerancia a Errores Ortográficos: El prompt inyecta contexto de la base de datos dinámicamente, permitiendo que la IA asocie términos mal escritos (ej: *"alumninio"*) al SKU correcto esperado en el pedido.

## 🛠️ Stack Tecnológico
- Core: Python 3
- Base de Datos: PostgreSQL (Transacciones ACID, Cláusulas ON CONFLICT DO UPDATE)
- Motor de IA: Ollama (`erp-logistica`)
- Modelo Cuantizado: El LLM base (`erp-logistica`) ha sido sometido a un proceso de cuantización para permitir su ejecución local fluida sin requerir hardware de grado servidor. Además, fue adaptado específicamente (mediante prompt engineering estricto y system prompts) para el dominio logístico, restringiendo su libertad creativa para garantizar que no alucine datos inexistentes y siempre devuelva formatos estructurados (JSON) predecibles.
- Interfaz de Usuario: Streamlit

## 📐 Arquitectura del Sistema
1. Intención de Lectura (Consulta de Stock): Frase del usuario ➔ LLM extrae SKU o Nombre ➔ Consulta segura vía SQL (`ILIKE`) ➔ LLM genera respuesta conversacional fluida.
2. Intención de Escritura (Recepción de Mercancía): Frase del usuario ➔ Activación de Máquina de Estados ➔ Validación cruzada con líneas del Pedido Seleccionado ➔ Confirmación y commit atómico en la base de datos.
