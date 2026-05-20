"""
Chatbot Empresarial - Backend Flask
Procesa PDFs de la carpeta 'libreria' y responde usando Google Gemini (GRATIS)
"""

import os
import json
import hashlib
from pathlib import Path
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import google.generativeai as genai

# ── Dependencias para PDF ────────────────────────────────────────────────────
try:
    import fitz  # PyMuPDF
    PDF_LIB = "pymupdf"
except ImportError:
    try:
        from pypdf import PdfReader
        PDF_LIB = "pypdf"
    except ImportError:
        PDF_LIB = None
        print("⚠️  Instala PyMuPDF: pip install pymupdf")

# ── Configuración ────────────────────────────────────────────────────────────
app = Flask(__name__, static_folder="static")
CORS(app)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "AIzaSyAbQtjXERmXul_zQOfYFFvsTpnvSpt2VTk")
LIBRERIA_DIR   = Path("libreria")
CACHE_FILE     = Path(".pdf_cache.json")
MAX_CONTEXT    = 14_000          # Gemini tiene ventana de contexto enorme
MODEL          = "gemini-2.0-flash"   # Gratis y muy capaz

genai.configure(api_key=GEMINI_API_KEY)
gemini_model = genai.GenerativeModel(MODEL)

# ── Utilidades PDF ───────────────────────────────────────────────────────────

def extract_text_pymupdf(pdf_path: Path) -> str:
    doc  = fitz.open(str(pdf_path))
    text = "\n".join(page.get_text() for page in doc)
    doc.close()
    return text


def extract_text_pypdf(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def extract_text(pdf_path: Path) -> str:
    if PDF_LIB == "pymupdf":
        return extract_text_pymupdf(pdf_path)
    elif PDF_LIB == "pypdf":
        return extract_text_pypdf(pdf_path)
    return ""


def file_hash(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


# ── Carga / caché de PDFs ────────────────────────────────────────────────────

def load_library() -> dict:
    LIBRERIA_DIR.mkdir(exist_ok=True)

    cache: dict = {}
    if CACHE_FILE.exists():
        try:
            cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
            cache = {}

    library: dict = {}
    updated = False

    pdf_files = list(LIBRERIA_DIR.glob("*.pdf"))
    if not pdf_files:
        print("⚠️  No se encontraron PDFs en ./libreria")

    for pdf in pdf_files:
        h = file_hash(pdf)
        if pdf.name in cache and cache[pdf.name]["hash"] == h:
            library[pdf.name] = cache[pdf.name]["text"]
        else:
            print(f"📄 Procesando: {pdf.name}")
            text = extract_text(pdf)
            library[pdf.name] = text
            cache[pdf.name]   = {"hash": h, "text": text}
            updated = True

    if updated:
        CACHE_FILE.write_text(
            json.dumps(cache, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    return library


def build_context(library: dict, question: str) -> str:
    keywords = set(question.lower().split())
    scored: list[tuple[int, str, str]] = []

    for name, text in library.items():
        lines      = text.split("\n")
        paragraphs = ["\n".join(lines[i:i+8]) for i in range(0, len(lines), 8)]
        for para in paragraphs:
            score = sum(1 for kw in keywords if kw in para.lower())
            scored.append((score, name, para))

    scored.sort(key=lambda x: x[0], reverse=True)

    context_parts: list[str] = []
    total_chars = 0
    seen_docs: set[str] = set()

    for score, name, para in scored:
        if total_chars >= MAX_CONTEXT:
            break
        header = f"[{name}]" if name not in seen_docs else ""
        chunk  = (header + "\n" + para).strip()
        context_parts.append(chunk)
        total_chars += len(chunk)
        seen_docs.add(name)

    return "\n\n".join(context_parts)


# ── Cargar librería al iniciar ───────────────────────────────────────────────
print("📚 Cargando librería de documentos...")
LIBRARY = load_library()
print(f"✅ {len(LIBRARY)} documento(s) cargados: {list(LIBRARY.keys())}")

# ── Historial de conversación (en memoria, por sesión) ───────────────────────
# Gemini usa su propio formato de historial: [{"role": "user"/"model", "parts": [...]}]
CONVERSATIONS: dict[str, list[dict]] = {}

# ── Rutas ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    data       = request.get_json(force=True)
    question   = data.get("message", "").strip()
    session_id = data.get("session_id", "default")

    if not question:
        return jsonify({"error": "Mensaje vacío"}), 400

    if not LIBRARY:
        return jsonify({
            "answer": "⚠️ No hay documentos en la carpeta **libreria/**. "
                      "Agrega archivos PDF y reinicia el servidor.",
            "sources": []
        })

    context = build_context(LIBRARY, question)
    sources = [
        name for name in LIBRARY
        if name.lower().replace(".pdf", "") in context.lower()
    ]

    system_prompt = f"""Eres un asistente empresarial experto que responde 
preguntas basándote EXCLUSIVAMENTE en los documentos corporativos proporcionados.

Reglas:
- Responde siempre en español, de forma clara y profesional.
- Si la información no está en los documentos, dilo claramente.
- Cita el documento fuente cuando sea posible.
- Usa formato Markdown para estructurar tu respuesta (listas, negritas, etc.).
- Sé conciso pero completo.

DOCUMENTOS DISPONIBLES: {', '.join(LIBRARY.keys()) or 'Ninguno'}

CONTEXTO RELEVANTE:
{context}
"""

    # Historial en formato Gemini
    history = CONVERSATIONS.setdefault(session_id, [])

    try:
        # Incluir system prompt como primer turno de usuario si no hay historial
        chat_history = history[-20:]  # últimas 10 interacciones

        convo = gemini_model.start_chat(history=chat_history)

        # En el primer mensaje de cada sesión, inyectamos el system prompt
        full_message = f"{system_prompt}\n\nPregunta del usuario: {question}" \
                       if not history else question

        response = convo.send_message(full_message)
        answer   = response.text

        # Guardar en formato Gemini
        history.append({"role": "user",  "parts": [full_message]})
        history.append({"role": "model", "parts": [answer]})
        CONVERSATIONS[session_id] = history[-20:]

        return jsonify({"answer": answer, "sources": sources})

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/reload", methods=["POST"])
def reload_library():
    global LIBRARY
    CACHE_FILE.unlink(missing_ok=True)
    LIBRARY = load_library()
    return jsonify({
        "message": f"{len(LIBRARY)} documento(s) cargados",
        "documents": list(LIBRARY.keys())
    })


@app.route("/api/documents", methods=["GET"])
def list_documents():
    return jsonify({
        "documents": list(LIBRARY.keys()),
        "count": len(LIBRARY)
    })


@app.route("/api/clear", methods=["POST"])
def clear_history():
    data       = request.get_json(force=True)
    session_id = data.get("session_id", "default")
    CONVERSATIONS.pop(session_id, None)
    return jsonify({"message": "Historial limpiado"})


# ── Main ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("\n🚀 Servidor iniciado en http://localhost:5000\n")
    app.run(debug=True, host="0.0.0.0", port=5000)
