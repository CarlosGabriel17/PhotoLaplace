let cropper = null;

// ==========================================
// 1. FONDO ANIMADO DE FÓRMULAS DE LAPLACE
// ==========================================
function iniciarFondoFormulas() {
  const canvas = document.getElementById("math-bg");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");

  const formulas = [
    "ℒ{f(t)} = F(s)",
    "∫₀^∞ e⁻ˢᵗ f(t) dt",
    "ℒ{tⁿ} = n! / sⁿ⁺¹",
    "ℒ{eᵃᵗ} = 1 / (s - a)",
    "ℒ{sin(kt)} = k / (s² + k²)",
    "ℒ{cos(kt)} = s / (s² + k²)",
    "ℒ⁻¹{F(s)} = f(t)",
    "ℒ{eᵃᵗ f(t)} = F(s - a)",
    "ℒ{sinh(kt)} = k / (s² - k²)",
    "ℒ{cosh(kt)} = s / (s² - k²)",
    "√(a² + b²)",
    "∑ aₙxⁿ",
    "∞",
    "π",
    "Δs",
    "∂/∂t"
  ];

  const colores = [
    "rgba(244, 63, 94, ",
    "rgba(129, 140, 248, ",
    "rgba(52, 211, 153, ",
    "rgba(148, 163, 184, "
  ];

  let ancho = 0;
  let alto = 0;
  let particulas = [];

  function ajustarTamano() {
    ancho = canvas.width = window.innerWidth;
    alto = canvas.height = window.innerHeight;
  }

  function crearParticula(aleatorioEnY = true) {
    const colorBase = colores[Math.floor(Math.random() * colores.length)];
    return {
      texto: formulas[Math.floor(Math.random() * formulas.length)],
      x: Math.random() * ancho,
      y: aleatorioEnY ? Math.random() * alto : alto + 40,
      vx: (Math.random() - 0.5) * 0.35,
      vy: -(0.22 + Math.random() * 0.45),
      size: 13 + Math.random() * 11,
      alpha: 0.1 + Math.random() * 0.18,
      rotacion: (Math.random() - 0.5) * 0.25,
      vRot: (Math.random() - 0.5) * 0.0015,
      colorBase
    };
  }

  function poblar() {
    const cantidad = Math.min(34, Math.max(16, Math.floor(ancho / 42)));
    particulas = Array.from({ length: cantidad }, () => crearParticula(true));
  }

  function dibujar() {
    ctx.clearRect(0, 0, ancho, alto);

    for (let i = 0; i < particulas.length; i++) {
      const p = particulas[i];
      p.x += p.vx;
      p.y += p.vy;
      p.rotacion += p.vRot;

      if (p.y < -50 || p.x < -160 || p.x > ancho + 160) {
        particulas[i] = crearParticula(false);
        continue;
      }

      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rotacion);
      ctx.font = `600 ${p.size}px "JetBrains Mono", monospace`;
      ctx.fillStyle = `${p.colorBase}${p.alpha})`;
      ctx.fillText(p.texto, 0, 0);
      ctx.restore();
    }

    requestAnimationFrame(dibujar);
  }

  ajustarTamano();
  poblar();
  dibujar();

  window.addEventListener("resize", () => {
    ajustarTamano();
    poblar();
  });
}

iniciarFondoFormulas();

// ==========================================
// 2. LÓGICA DE CÁMARA, RECORTE Y RESOLUCIÓN
// ==========================================
const tabs = document.querySelectorAll(".tab");
const panelCamara = document.getElementById("panel-camara");
const panelManual = document.getElementById("panel-manual");

const inputCamara = document.getElementById("input-camara");
const inputGaleria = document.getElementById("input-galeria");
const cropWrapper = document.getElementById("crop-wrapper");
const imagenPreview = document.getElementById("imagen-preview");

const btnRotar = document.getElementById("btn-rotar");
const btnCancelarCrop = document.getElementById("btn-cancelar-crop");
const btnEscanear = document.getElementById("btn-escanear");

const manualTipo = document.getElementById("manual-tipo");
const manualExpr = document.getElementById("manual-expr");
const btnResolverManual = document.getElementById("btn-resolver-manual");

const editTipo = document.getElementById("edit-tipo");
const editExpr = document.getElementById("edit-expr");
const btnRecalcular = document.getElementById("btn-recalcular");

const loader = document.getElementById("loader");
const errorBox = document.getElementById("error-box");
const resultados = document.getElementById("resultados");

tabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    tabs.forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");
    const target = tab.dataset.tab;
    panelCamara.classList.toggle("hidden", target !== "camara");
    panelManual.classList.toggle("hidden", target !== "manual");
  });
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    manualTipo.value = chip.dataset.tipo;
    manualExpr.value = chip.dataset.expr;
    enviarTexto(chip.dataset.expr, chip.dataset.tipo);
  });
});

function manejarArchivoImagen(event) {
  const archivo = event.target.files?.[0];
  if (!archivo) return;

  ocultarError();
  const url = URL.createObjectURL(archivo);
  imagenPreview.src = url;
  cropWrapper.classList.remove("hidden");

  if (cropper) {
    cropper.destroy();
  }

  imagenPreview.onload = () => {
    cropper = new Cropper(imagenPreview, {
      viewMode: 1,
      autoCropArea: 0.78,
      responsive: true,
      background: false,
      movable: true,
      zoomable: true,
      rotatable: true,
    });
  };

  event.target.value = "";
}

inputCamara.addEventListener("change", manejarArchivoImagen);
inputGaleria.addEventListener("change", manejarArchivoImagen);

btnRotar.addEventListener("click", () => {
  if (cropper) cropper.rotate(90);
});

btnCancelarCrop.addEventListener("click", () => {
  if (cropper) {
    cropper.destroy();
    cropper = null;
  }
  cropWrapper.classList.add("hidden");
});

btnEscanear.addEventListener("click", () => {
  if (!cropper) return;

  const canvas = cropper.getCroppedCanvas({
    maxWidth: 1400,
    maxHeight: 1400,
    fillColor: "#ffffff",
  });

  if (!canvas) {
    mostrarError("No se pudo recortar la imagen. Intenta de nuevo.");
    return;
  }

  canvas.toBlob(
    async (blob) => {
      if (!blob) {
        mostrarError("Error al preparar la imagen recortada.");
        return;
      }

      const formData = new FormData();
      formData.append("imagen", blob, "ecuacion.jpg");

      mostrarLoader(true);
      ocultarError();

      try {
        const res = await fetch("/api/escanear", {
          method: "POST",
          body: formData,
        });
        const data = await res.json();

        if (!res.ok) {
          throw new Error(data.detail || "No se pudo resolver la ecuación.");
        }

        renderizarResultados(data);
        cropWrapper.classList.add("hidden");
        if (cropper) {
          cropper.destroy();
          cropper = null;
        }
      } catch (err) {
        mostrarError(err.message);
      } finally {
        mostrarLoader(false);
      }
    },
    "image/jpeg",
    0.92
  );
});

async function enviarTexto(expresion, tipo) {
  if (!expresion.trim()) {
    mostrarError("Escribe una expresión matemática primero.");
    return;
  }

  mostrarLoader(true);
  ocultarError();

  try {
    const res = await fetch("/api/resolver-texto", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ expresion, tipo }),
    });
    const data = await res.json();

    if (!res.ok) {
      throw new Error(data.detail || "Error al calcular la expresión.");
    }

    renderizarResultados(data);
  } catch (err) {
    mostrarError(err.message);
  } finally {
    mostrarLoader(false);
  }
}

btnResolverManual.addEventListener("click", () => {
  enviarTexto(manualExpr.value, manualTipo.value);
});

btnRecalcular.addEventListener("click", () => {
  enviarTexto(editExpr.value, editTipo.value);
});

function renderKatex(elemento, latex) {
  try {
    katex.render(latex, elemento, {
      throwOnError: false,
      displayMode: true,
    });
  } catch {
    elemento.textContent = latex;
  }
}

function renderizarResultados(data) {
  const { ocr, solucion } = data;

const latexOriginal = (ocr.latex_detectado || solucion.problema_latex).replace(/^\$+|\$+$/g, "");
renderKatex(document.getElementById("math-problema"), latexOriginal);

  const badge = document.getElementById("badge-confianza");
  badge.className = "badge";
  if (ocr.confianza === "media") {
    badge.classList.add("media");
    badge.textContent = "Confianza media — verifica";
  } else if (ocr.confianza === "baja") {
    badge.classList.add("baja");
    badge.textContent = "Trazo borroso — verifica";
  } else {
    badge.textContent = "Alta precisión";
  }

  const ocrNota = document.getElementById("ocr-nota");
  if (ocr.observacion) {
    ocrNota.textContent = `Nota del lector: ${ocr.observacion}`;
    ocrNota.classList.remove("hidden");
  } else {
    ocrNota.classList.add("hidden");
  }

  editTipo.value = solucion.tipo;
  editExpr.value = solucion.expresion_sympy;

  renderKatex(document.getElementById("math-solucion"), solucion.resultado_latex);

  const listaPasos = document.getElementById("lista-pasos");
  listaPasos.innerHTML = "";

  solucion.pasos.forEach((paso, index) => {
    const div = document.createElement("div");
    div.className = "step-item";

    const head = document.createElement("div");
    head.className = "step-head";

    const num = document.createElement("span");
    num.className = "step-num";
    num.textContent = String(index + 1);

    const titulo = document.createElement("div");
    titulo.className = "step-title";
    titulo.textContent = paso.titulo;

    head.appendChild(num);
    head.appendChild(titulo);

    const desc = document.createElement("div");
    desc.className = "step-desc";
    desc.textContent = paso.explicacion;

    const math = document.createElement("div");
    math.className = "step-math";
    renderKatex(math, paso.latex);

    div.appendChild(head);
    div.appendChild(desc);
    div.appendChild(math);
    listaPasos.appendChild(div);
  });

  resultados.classList.remove("hidden");
  resultados.scrollIntoView({ behavior: "smooth", block: "start" });
}

function mostrarLoader(activo) {
  loader.classList.toggle("hidden", !activo);
}

function mostrarError(mensaje) {
  errorBox.textContent = mensaje;
  errorBox.classList.remove("hidden");
}

function ocultarError() {
  errorBox.classList.add("hidden");
}