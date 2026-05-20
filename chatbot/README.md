# 🏢 Asistente Empresarial — Chatbot con PDFs + OpenAI

Un chatbot inteligente que lee tus documentos empresariales (PDFs) y responde preguntas usando OpenAI GPT.

---

## 📁 Estructura del proyecto

```
proyecto/
├── app.py                  ← Backend Flask
├── requirements.txt        ← Dependencias Python
├── libreria/               ← 📂 COLOCA TUS PDFs AQUÍ
│   ├── manual_empresa.pdf
│   ├── politica_ventas.pdf
│   └── informe_financiero.pdf
└── static/
    └── index.html          ← Frontend del chatbot
```

---

## ⚡ Instalación rápida

### 1. Crea el entorno virtual
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Mac / Linux
source venv/bin/activate
```

### 2. Instala dependencias
```bash
pip install -r requirements.txt
```

### 3. Configura tu API Key de OpenAI

**Opción A — Variable de entorno (recomendado):**
```bash
# Windows (PowerShell)
$env:OPENAI_API_KEY = "sk-..."

# Mac / Linux
export OPENAI_API_KEY="sk-..."
```

**Opción B — Edita `app.py`:**
```python
OPENAI_API_KEY = "sk-TU_CLAVE_AQUI"
```

### 4. Agrega tus PDFs
Coloca todos tus archivos PDF dentro de la carpeta `libreria/`.

### 5. Inicia el servidor
```bash
python app.py
```

### 6. Abre el chatbot
Visita: **http://localhost:5000**

---

## 🔧 API Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| `POST` | `/api/chat` | Enviar pregunta al chatbot |
| `GET`  | `/api/documents` | Listar documentos cargados |
| `POST` | `/api/reload` | Recargar PDFs sin reiniciar |
| `POST` | `/api/clear` | Limpiar historial de sesión |

### Ejemplo de uso de la API:
```bash
curl -X POST http://localhost:5000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "¿Cuáles son los objetivos de ventas?", "session_id": "usuario1"}'
```

---

## 💡 Características

- ✅ Extrae texto de múltiples PDFs automáticamente
- ✅ Caché inteligente: solo re-procesa PDFs que cambiaron
- ✅ Búsqueda por relevancia de fragmentos
- ✅ Historial de conversación por sesión
- ✅ Renderizado Markdown en respuestas
- ✅ Indicador de fuentes (qué PDF contiene la respuesta)
- ✅ Recarga de documentos sin reiniciar el servidor
- ✅ Diseño responsive

---

## 🛠 Solución de problemas

**Error `No module named 'fitz'`:**
```bash
pip install pymupdf
```

**Error de API Key:**
Verifica que `OPENAI_API_KEY` esté correctamente configurada.

**No aparecen documentos:**
Asegúrate de que la carpeta `libreria/` existe y contiene archivos `.pdf`.
