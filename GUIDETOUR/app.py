from pathlib import Path
from flask import Flask, render_template, request, url_for, session, redirect, send_file, jsonify
from sentence_transformers import SentenceTransformer, util, InputExample, losses
from torch.utils.data import DataLoader
import pandas as pd
import numpy as np
import json
import os
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from datetime import datetime

# ---------------------------
# Config y paths
# ---------------------------
app = Flask(__name__)
app.secret_key = "superclave_turistica123"  # cambia por una más segura en prod

BASE_DIR = Path(__file__).resolve().parent

# recursos del sistema / tu proyecto
EXCEL_PATH   = BASE_DIR / "data" / "datos.xlsx"
INDICES_PATH = BASE_DIR / "indices.txt"
MODEL_DIR    = BASE_DIR / "cartagena_finetuned_moderno"
STATIC_IMGS_SUBFOLDER = "imagenes"

# archivo simple para usuarios (JSON)
USUARIOS_PATH = BASE_DIR / "usuarios.json"
CERTS_FOLDER = BASE_DIR / "certificados"
if not CERTS_FOLDER.exists():
    CERTS_FOLDER.mkdir(parents=True, exist_ok=True)

# ---------------------------
# Carga / entrenamiento del modelo (tu código original)
# ---------------------------
if not MODEL_DIR.exists():
    print(" Entrenando modelo desde cero...")
    model = SentenceTransformer('msmarco-distilbert-base-tas-b')

    df = pd.read_excel(EXCEL_PATH, engine="openpyxl")
    ejemplos = [
        InputExample(texts=[row['x'], row['y']])
        for _, row in df.iterrows()
    ]
    loader = DataLoader(ejemplos, shuffle=True, batch_size=4)
    loss_fn = losses.MultipleNegativesRankingLoss(model)
    model.fit(
        train_objectives=[(loader, loss_fn)],
        epochs=3,
        warmup_steps=10,
        show_progress_bar=True
    )
    model.save(str(MODEL_DIR), safe_serialization=False)
else:
    print(" Modelo ya entrenado. Cargando desde disco...")
    model = SentenceTransformer(str(MODEL_DIR))

# ---------------------------
# Lee documentos / indices / imágenes
# ---------------------------
with open(INDICES_PATH, "r", encoding="utf-8") as f:
    documents = [line.strip() for line in f if line.strip()]

imagenes = [
    "ciudad_amurallada.jpg",
    "cafe_del_mar.jpg",
    "bocagrande.jpg",
    "castillo_san_felipe.jpg",
    "la_cevicheria.jpg",
    "islas_rosario.jpg",
    "chiva_rumbera.jpg",
    "getsemani.jpg",
    "mercado_basurto.jpg",
    "la_popa.jpg",
    "aereo.jpg",
    "transca.jpg",
    "paseobahia.jpg",
    "utb.jpg",
    "udc.jpg",
    "serrezuela.jpg",
    "plazaboca.jpg",
    "museo.jpg",
    "manzana.jpg",
    "terminal.jpg"
]

# embeddings precomputados
doc_embeddings = model.encode(documents, convert_to_tensor=True)

# ---------------------------
# Cursos disponibles (puedes editar / cargar desde archivo)
# ---------------------------
cursos_disponibles = [
    "guia-turistico",
    "primeros-auxilios-basicos",
    "atencion-al-cliente-turistico",
    "patrimonio-cultural",
    "servicio-al-turista",
    "ingles-basico-para-turismo"
]

# ---------------------------
# Helpers: usuarios JSON
# ---------------------------
def load_usuarios():
    if USUARIOS_PATH.exists():
        with open(USUARIOS_PATH, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except Exception:
                return {}
    return {}

def save_usuarios(db):
    with open(USUARIOS_PATH, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=4, ensure_ascii=False)

# ---------------------------
# Rutas
# ---------------------------

# INDEX: tu buscador original (acepta POST con campo 'query')
@app.route("/", methods=["GET", "POST"])
def index():
    resultados = []

    if request.method == "POST":
        query = request.form.get("query", "").strip()
        if query:
            q_emb = model.encode(query, convert_to_tensor=True)
            scores = util.pytorch_cos_sim(q_emb, doc_embeddings)[0]
            top_k = 3
            top_idxs = np.argsort(-scores.cpu().numpy())[:top_k]

            # Construye resultados con URL a static
            for i in top_idxs:
                resultados.append({
                    "texto": documents[i],
                    "imagen_url": url_for('static', filename=f"{STATIC_IMGS_SUBFOLDER}/{imagenes[i]}"),
                    "score": f"{scores[i]:.4f}"
                })

    return render_template("index.html", resultados=resultados)

# RUTA /chat para tu JS sendMessage (devuelve reply)
@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json() or {}
    message = data.get("message", "").strip()
    if not message:
        return jsonify({"reply": "No enviaste mensaje."})

    # Usamos la misma lógica de búsqueda para generar una "respuesta"
    q_emb = model.encode(message, convert_to_tensor=True)
    scores = util.pytorch_cos_sim(q_emb, doc_embeddings)[0]
    top_idx = int(np.argmax(scores.cpu().numpy()))
    reply = documents[top_idx]
    return jsonify({"reply": reply})

# Registro (muestra formulario y procesa)
@app.route("/registrar", methods=["GET", "POST"])
def registrar():
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        apellidos = request.form.get("apellidos", "").strip()
        correo = request.form.get("correo", "").strip().lower()
        cedula = request.form.get("cedula", "").strip()

        if not all([nombre, apellidos, correo, cedula]):
            return "Faltan datos", 400

        db = load_usuarios()
        if correo in db:
            # si ya existe por correo, devuelve login o sobrescribe? aquí evitamos duplicados.
            return "Usuario ya registrado con ese correo", 400

        db[correo] = {
            "nombre": nombre,
            "apellidos": apellidos,
            "correo": correo,
            "cedula": cedula,
            "cursos": {}  # dict curso_id -> completed (True/False)
        }
        save_usuarios(db)
        session["usuario"] = correo  # inicia sesión
        return redirect(url_for("cursos"))

    # GET -> muestra formulario (crea template templates/registro.html)
    return render_template("registro.html")

# Login (por correo + cédula)
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        correo = request.form.get("correo", "").strip().lower()
        cedula = request.form.get("cedula", "").strip()

        db = load_usuarios()
        user = db.get(correo)
        if not user or user.get("cedula") != cedula:
            return "Credenciales incorrectas", 400

        session["usuario"] = correo
        return redirect(url_for("cursos"))

    return render_template("login.html")

# Logout
@app.route("/logout")
def logout():
    session.pop("usuario", None)
    return redirect(url_for("index"))

# Página de cursos (solo para usuarios logeados)
@app.route("/cursos")
def cursos():
    correo = session.get("usuario")
    if not correo:
        return redirect(url_for("login"))

    db = load_usuarios()
    usuario = db.get(correo, {})

    # Lista de cursos (front maneja progreso)
    cursos_disponibles = [
    "guia-turistico",
    "primeros-auxilios-basicos",
    "atencion-al-cliente-turistico",
    "patrimonio-cultural",
    "servicio-al-turista",
    "ingles-basico-para-turismo"
]
    return render_template("cursos.html", cursos=cursos_disponibles, usuario=usuario)


# Ruta para generar y descargar certificado PDF
@app.route("/certificado/<slug>")
def certificado(slug):
    slug = slug.lower().strip()
    correo = session.get("usuario")
    if slug not in cursos_disponibles:
        print("Slug recibido:", slug)
        print("Lista cursos:", cursos_disponibles)
        return "Curso no encontrado", 404
    # Validar curso existente
    if slug not in cursos_disponibles:
        return "Curso no encontrado", 404

    # Cargar usuario
    db = load_usuarios()
    user = db.get(correo)
    if user is None:
        return "Usuario no encontrado", 404

    # Marcar curso como completado
    user_cursos = user.get("cursos", {})
    user_cursos[slug] = True
    user["cursos"] = user_cursos
    db[correo] = user
    save_usuarios(db)

    # Nombre bonito del curso
    nombre_curso = slug.replace("-", " ").title()

    # Crear PDF
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    filename = f"{correo.replace('@','_')}_{slug}_{timestamp}.pdf"
    path = CERTS_FOLDER / filename

    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter

    nombre_completo = f"{user.get('nombre','')} {user.get('apellidos','')}"
    cedula = user.get("cedula", "Sin cédula")

    # Encabezado con logo
    logo_path = BASE_DIR / "static" / "logo.png"
    if logo_path.exists():
        c.drawImage(str(logo_path), 50, height - 150, width=120, preserveAspectRatio=True, mask='auto')

    c.setFont("Helvetica-Bold", 24)
    c.drawCentredString(width/2, height - 100, "CERTIFICADO DE FINALIZACIÓN")

    c.setFont("Helvetica", 14)
    c.drawCentredString(width/2, height - 150, f"Se certifica que {nombre_completo}")
    c.drawCentredString(width/2, height - 170, f"Cédula: {cedula}")
    c.drawCentredString(width/2, height - 200, f"Ha completado el curso:")
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(width/2, height - 230, nombre_curso)

    c.setFont("Helvetica", 12)
    c.drawCentredString(width/2, height - 280, f"Fecha: {datetime.now().strftime('%d/%m/%Y')}")
    c.drawCentredString(width/2, height - 300, "Fundación de Capacitación Turística - GuideTourBot")

    c.save()

    return send_file(str(path), as_attachment=True)

# Ruta para marcar curso como incompleto (opcional)
@app.route("/marcar_incompleto/<int:curso_id>", methods=["POST"])
def marcar_incompleto(curso_id):
    correo = session.get("usuario")
    if not correo:
        return jsonify({"ok": False, "msg": "No autenticado"}), 401

    db = load_usuarios()
    user = db.get(correo)
    if not user:
        return jsonify({"ok": False, "msg": "Usuario no existe"}), 404

    user_cursos = user.get("cursos", {})
    user_cursos[str(curso_id)] = False
    user["cursos"] = user_cursos
    db[correo] = user
    save_usuarios(db)
    return jsonify({"ok": True})

# ---------------------------
# Run
# ---------------------------
if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
