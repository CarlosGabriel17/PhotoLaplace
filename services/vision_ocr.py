from __future__ import annotations
import io
import json
import os
from pathlib import Path
from PIL import Image, ImageOps, ImageEnhance
from google import genai
from google.genai import types
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH, override=False)

PROMPT_OCR = """
Eres un sistema OCR matemático de precisión experta especializado en Transformadas de Laplace y cálculo.
Analiza la imagen recortada (puede ser libreta cuadriculada con lápiz, pizarrón, iPad o texto impreso).

Reglas estrictas:
1. Ignora las líneas de cuadrícula, márgenes o tachones fuera de la ecuación principal.
2. Clasifica el tipo de problema:
   - "laplace_directa": si aparece L{...}, L[...], "Laplace de...", o una función f(t) en variable t.
   - "laplace_inversa": si aparece L^-1{...}, L^{-1}[...], o una fracción en variable s (F(s)).
   - "basica": si es aritmética o álgebra numérica sin Laplace (+, -, *, /, potencias, raíces).
3. Desambigua trazos a mano con criterio matemático:
   - Dentro de Laplace directa, un trazo vertical cruzado suele ser la variable 't', NO '+'.
   - En Laplace inversa, un trazo curvo en el denominador suele ser la variable 's', NO '5'.
   - Diferencia con cuidado '4' escrito a mano de 't' o 'u', y '2' de 'z'.
   - 'sen' o 'sin' siempre escríbelo como 'sin'.
   - Exponenciales e^(at) escríbelas como exp(a*t).
   - POTENCIAS TRIGONOMÉTRICAS: cos^2(2t) DEBE escribirse como cos(2*t)**2 (NUNCA cos**2(2*t)). Igual para sin(k*t)**n, sinh(k*t)**n, cosh(k*t)**n.
   - Raíz cuadrada: sqrt(...). Raíz cúbica: (...) **(1/3).
4. En "expresion_sympy" devuelve ÚNICAMENTE lo que está DENTRO de L{...} o L^-1{...} (sin L, sin f(t)=, sin F(s)=), en sintaxis exacta de Python/SymPy (* obligatorio en multiplicaciones, ** para potencias, paréntesis completos).
   Ejemplos exactos:
   - L{4 cos^2(2t)} -> "4*cos(2*t)**2"
   - L{3t^2 + 5e^{2t} - sen(4t)} -> "3*t**2 + 5*exp(2*t) - sin(4*t)"
   - L{e^{3t} cos(2t)} -> "exp(3*t)*cos(2*t)"
   - L^{-1}{2/(s-3) + 4/s^3} -> "2/(s - 3) + 4/s**3"
   - (18 + 6) * sqrt(25) / 4 -> "(18 + 6)*sqrt(25)/4"
5. Antes de responder, revisa mentalmente cada coeficiente, exponente, paréntesis y signo contra la imagen original.

Responde EXCLUSIVAMENTE con un JSON válido con esta estructura exacta:
{
  "tipo": "laplace_directa" | "laplace_inversa" | "basica",
  "expresion_sympy": "expresion en sintaxis python/sympy",
  "latex_detectado": "representacion en LaTeX de la foto original",
  "confianza": "alta" | "media" | "baja",
  "observacion": "breve comentario en español solo si algún trazo fue dudoso; si se leyó claro, cadena vacía"
}
"""


def _preprocesar_imagen(image_bytes: bytes) -> tuple[bytes, str]:
    """Corrige orientación de cámara y mejora contraste/nitidez para lápiz sobre libreta."""
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img = ImageOps.exif_transpose(img).convert("RGB")

        w, h = img.size
        if w < 700:
            factor = 700 / max(w, 1)
            img = img.resize((int(w * factor), int(h * factor)), Image.Resampling.LANCZOS)
        elif max(w, h) > 1600:
            img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)

        img = ImageOps.autocontrast(img, cutoff=1)
        img = ImageEnhance.Contrast(img).enhance(1.25)
        img = ImageEnhance.Sharpness(img).enhance(1.5)

        salida = io.BytesIO()
        img.save(salida, format="JPEG", quality=95)
        return salida.getvalue(), "image/jpeg"
    except Exception:
        return image_bytes, "image/jpeg"


def reconocer_ecuacion(image_bytes: bytes, mime_type: str = "image/jpeg") -> dict:
    if ENV_PATH.exists():
        load_dotenv(dotenv_path=ENV_PATH, override=False)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Falta configurar la variable GEMINI_API_KEY en el servidor.")

    imagen_limpia, mime_limpio = _preprocesar_imagen(image_bytes)
    client = genai.Client(api_key=api_key)

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=[
            types.Part.from_bytes(data=imagen_limpia, mime_type=mime_limpio),
            PROMPT_OCR,
        ],
        config=types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
        ),
    )

    texto = response.text.strip()
    if texto.startswith("```"):
        texto = texto.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    data = json.loads(texto)

    tipo = data.get("tipo", "basica")
    if tipo not in ("laplace_directa", "laplace_inversa", "basica"):
        tipo = "basica"

    return {
        "tipo": tipo,
        "expresion_sympy": str(data.get("expresion_sympy", "")).strip(),
        "latex_detectado": str(data.get("latex_detectado", "")).strip(),
        "confianza": data.get("confianza", "media"),
        "observacion": data.get("observacion", ""),
    }