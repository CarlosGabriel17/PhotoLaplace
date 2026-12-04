from pathlib import Path
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from services.vision_ocr import reconocer_ecuacion
from services.math_solver import resolver_problema

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="PhotoLaplace - Photomath de Laplace")

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class TextoRequest(BaseModel):
    expresion: str
    tipo: str = "laplace_directa"  # "laplace_directa", "laplace_inversa", "basica"


@app.get("/")
def home():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.post("/api/escanear")
async def escanear_imagen(imagen: UploadFile = File(...)):
    try:
        contenido = await imagen.read()
        if not contenido:
            raise HTTPException(status_code=400, detail="La imagen está vacía.")

        mime_type = imagen.content_type or "image/jpeg"
        ocr = reconocer_ecuacion(contenido, mime_type=mime_type)

        if not ocr["expresion_sympy"]:
            raise HTTPException(
                status_code=422,
                detail="No se detectó ninguna fórmula matemática en el recorte. Intenta acercar más la cámara.",
            )

        solucion = resolver_problema(ocr["expresion_sympy"], ocr["tipo"])
        return {
            "ok": True,
            "ocr": ocr,
            "solucion": solucion,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error al procesar la ecuación: {str(e)}")


@app.post("/api/resolver-texto")
async def resolver_desde_texto(req: TextoRequest):
    try:
        solucion = resolver_problema(req.expresion, req.tipo)
        return {
            "ok": True,
            "ocr": {
                "tipo": req.tipo,
                "expresion_sympy": solucion["expresion_sympy"],
                "latex_detectado": solucion["problema_latex"],
                "confianza": "alta",
                "observacion": "",
            },
            "solucion": solucion,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Revisa la sintaxis de la expresión: {str(e)}")