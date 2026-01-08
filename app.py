import os
import re
import pdfplumber
from docx import Document
from bs4 import BeautifulSoup
from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from werkzeug.utils import secure_filename
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# ------------------ FLASK SETUP ------------------

app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ------------------ TEXT UTILITIES ------------------

def normalize(text):
    if not text:
        return ""
    text = text.lower()
    text = re.sub(r'[^a-z\s]', ' ', text)
    words = re.findall(r'\b[a-z]{3,15}\b', text)
    return " ".join(words)

def split_sentences(text):
    if not text:
        return []
    sentences = re.split(r'(?<=[.!?])\s+', text)
    return [s.strip() for s in sentences if len(s.strip()) > 20]

# ------------------ FILE TEXT EXTRACTION ------------------

def extract_text(path):
    ext = path.split('.')[-1].lower()

    try:
        if ext == "pdf":
            text = ""
            with pdfplumber.open(path) as pdf:
                for page in pdf.pages:
                    t = page.extract_text()
                    if t:
                        text += t + " "
            return text

        elif ext == "docx":
            return "\n".join(p.text for p in Document(path).paragraphs)

        elif ext == "xml":
            with open(path, 'r', encoding="utf-8", errors="ignore") as f:
                soup = BeautifulSoup(f, "xml")
                return soup.get_text(separator=' ')

        else:  # txt
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()

    except Exception:
        return ""

# ------------------ SENTENCE SIMILARITY ------------------

def find_similar_sentences(text1, text2, threshold=0.75):
    s1 = split_sentences(text1)
    s2 = split_sentences(text2)

    c1 = [normalize(s) for s in s1]
    c2 = [normalize(s) for s in s2]

    if not c1 or not c2:
        return []

    vectors = TfidfVectorizer(stop_words="english").fit_transform(c1 + c2)
    v1 = vectors[:len(c1)]
    v2 = vectors[len(c1):]

    sims = cosine_similarity(v1, v2)

    matches = []
    for i in range(len(s1)):
        for j in range(len(s2)):
            if sims[i][j] >= threshold:
                matches.append({
                    "file1_sentence": s1[i],
                    "file2_sentence": s2[j],
                    "similarity": round(sims[i][j] * 100, 2)
                })

    return matches

# ------------------ ROUTES ------------------

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/compare", methods=["POST"])
def compare():
    f1 = request.files.get("file1")
    f2 = request.files.get("file2")

    if not f1 or not f2:
        return jsonify({"error": "Upload two files"}), 400

    p1 = os.path.join(UPLOAD_FOLDER, secure_filename(f1.filename))
    p2 = os.path.join(UPLOAD_FOLDER, secure_filename(f2.filename))

    try:
        f1.save(p1)
        f2.save(p2)

        t1 = extract_text(p1)
        t2 = extract_text(p2)

        n1 = normalize(t1)
        n2 = normalize(t2)

        if not n1 or not n2:
            score = 0
        else:
            vec = TfidfVectorizer(stop_words="english")
            mat = vec.fit_transform([n1, n2])
            score = cosine_similarity(mat[0], mat[1])[0][0] * 100

        similar = find_similar_sentences(t1, t2) if score > 85 else []

        return jsonify({
            "status": "MATCH" if score > 85 else "MISMATCH",
            "similarity_score": f"{round(score, 2)}%",
            "similar_sentences": similar[:20]
        })

    finally:
        if os.path.exists(p1): os.remove(p1)
        if os.path.exists(p2): os.remove(p2)

# ------------------ RUN ------------------

if __name__ == "__main__":
    app.run(debug=True)
