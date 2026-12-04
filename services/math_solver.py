from __future__ import annotations
import re
import sympy as sp
from sympy.simplify.fu import TRpower, TR8
from sympy.parsing.sympy_parser import (
    parse_expr,
    standard_transformations,
    implicit_multiplication_application,
    convert_xor,
)

# Variables simbólicas (t positivo evita factores innecesarios de Heaviside(t))
t = sp.Symbol("t", real=True, positive=True)
s = sp.Symbol("s", real=True)

TRANSFORMATIONS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)

LOCAL_DICT = {
    "t": t,
    "s": s,
    "e": sp.E,
    "E": sp.E,
    "pi": sp.pi,
    "exp": sp.exp,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "sinh": sp.sinh,
    "cosh": sp.cosh,
    "sqrt": sp.sqrt,
    "ln": sp.log,
    "log": sp.log,
    "Abs": sp.Abs,
}


def limpiar_expresion_texto(texto: str) -> str:
    """Normaliza notación en español, potencias trigonométricas y símbolos."""
    limpio = texto.strip()
    limpio = limpio.replace("×", "*").replace("÷", "/").replace("−", "-")
    limpio = limpio.replace("senh(", "sinh(").replace("sen(", "sin(")
    limpio = limpio.replace("√(", "sqrt(")
    limpio = re.sub(r"\^", "**", limpio)

    # Convierte cos**2(2t) o sin**3(4t) -> (cos(2t))**2 para que SymPy no falle
    limpio = re.sub(
        r"\b(sin|cos|tan|sinh|cosh)\s*\*\*\s*(\d+)\s*\(([^()]+)\)",
        r"(\1(\3))**\2",
        limpio,
    )
    return limpio


def parsear_expresion(texto: str, evaluate: bool = True) -> sp.Expr:
    limpio = limpiar_expresion_texto(texto)
    if not limpio:
        raise ValueError("La expresión está vacía.")
    return parse_expr(
        limpio,
        local_dict=LOCAL_DICT,
        transformations=TRANSFORMATIONS,
        evaluate=evaluate,
    )


def _coef_lineal(arg: sp.Expr, var: sp.Symbol):
    """Si arg es exactamente k*var (sin término independiente), devuelve k; si no, None."""
    try:
        poly = sp.Poly(arg, var)
        if poly.degree() == 1 and poly.nth(0) == 0:
            return sp.simplify(poly.nth(1))
    except Exception:
        pass
    return None


def _tiene_potencia_o_producto_trig(expr: sp.Expr) -> bool:
    """Detecta si hay sin^n, cos^n o productos entre funciones trigonométricas."""
    for sub in sp.preorder_traversal(expr):
        if sub.is_Pow and sub.base.func in (sp.sin, sp.cos) and sub.exp.is_integer and sub.exp >= 2:
            return True
        if sub.is_Mul:
            trig_count = sum(1 for a in sub.args if a.func in (sp.sin, sp.cos))
            if trig_count >= 2:
                return True
    return False


def _identidad_trig_aplicada(expr: sp.Expr) -> str:
    """Devuelve la identidad trigonométrica principal aplicada para explicarla al usuario."""
    for sub in sp.preorder_traversal(expr):
        if sub.is_Pow and sub.exp == 2:
            if sub.base.func == sp.cos:
                return r"\cos^2(\theta) = \frac{1 + \cos(2\theta)}{2}"
            if sub.base.func == sp.sin:
                return r"\sin^2(\theta) = \frac{1 - \cos(2\theta)}{2}"
        if sub.is_Mul:
            funcs = [a.func for a in sub.args if a.func in (sp.sin, sp.cos)]
            if sp.sin in funcs and sp.cos in funcs:
                return r"\sin(A)\cos(B) = \frac{1}{2}[\sin(A+B) + \sin(A-B)]"
            if funcs.count(sp.cos) >= 2:
                return r"\cos(A)\cos(B) = \frac{1}{2}[\cos(A-B) + \cos(A+B)]"
            if funcs.count(sp.sin) >= 2:
                return r"\sin(A)\sin(B) = \frac{1}{2}[\cos(A-B) - \cos(A+B)]"
    return r"\text{Identidades de reducción de potencia y producto a suma}"


def _evaluar_subpaso_basico(expr: sp.Expr, modo: str) -> sp.Expr:
    """Evalúa selectivamente nodos del árbol respetando la jerarquía de operaciones."""
    if not expr.args:
        return expr

    with sp.evaluate(False):
        if modo == "parentesis":
            # Evalúa sumas/restas encerradas dentro de multiplicaciones, divisiones o potencias
            if expr.is_Mul or expr.is_Pow:
                nuevos = []
                for arg in expr.args:
                    if arg.is_Add:
                        nuevos.append(sp.simplify(arg))
                    else:
                        nuevos.append(_evaluar_subpaso_basico(arg, modo))
                return expr.func(*nuevos, evaluate=False)
            return expr.func(*[_evaluar_subpaso_basico(a, modo) for a in expr.args], evaluate=False)

        if modo == "potencias_raices":
            # Evalúa potencias y raíces (excluyendo división x**-1)
            if expr.is_Pow and expr.exp != -1:
                base_eval = _evaluar_subpaso_basico(expr.base, modo)
                exp_eval = _evaluar_subpaso_basico(expr.exp, modo)
                return sp.simplify(base_eval**exp_eval)
            return expr.func(*[_evaluar_subpaso_basico(a, modo) for a in expr.args], evaluate=False)

        if modo == "mult_div":
            if expr.is_Mul:
                return sp.simplify(expr)
            return expr.func(*[_evaluar_subpaso_basico(a, modo) for a in expr.args], evaluate=False)

    return expr


def _normalizar_signos(expr: sp.Expr) -> sp.Expr:
    """Convierte Mul(-1, 5) en -5 para que SymPy no imprima (-1) 5."""
    if not expr.args:
        return expr
    args = [_normalizar_signos(a) for a in expr.args]
    if expr.is_Mul and len(args) == 2:
        if args[0] == -1 and args[1].is_Number:
            return -args[1]
        if args[1] == -1 and args[0].is_Number:
            return -args[0]
    try:
        return expr.func(*args, evaluate=False)
    except TypeError:
        return expr.func(*args)


def _latex_basica(expr: sp.Expr) -> str:
    """Genera LaTeX respetando el orden original y sin signos (-1)."""
    txt = sp.latex(_normalizar_signos(expr), order="none")
    txt = re.sub(r"\+\s*\\left\(-1\\right\)\s*", "- ", txt)
    txt = re.sub(r"\\left\(-1\\right\)\s*", "-", txt)
    return txt


def resolver_basica(expr_str: str) -> dict:
    pasos = []

    expr_actual = parsear_expresion(expr_str, evaluate=False)
    latex_actual = _latex_basica(expr_actual)

    pasos.append({
        "titulo": "Identificación de la expresión",
        "explicacion": "Se reconoce la operación completa respetando paréntesis, raíces y signos.",
        "latex": latex_actual,
    })

    # 1. Paréntesis internos
    try:
        tras_par = _evaluar_subpaso_basico(expr_actual, "parentesis")
        if _latex_basica(tras_par) != latex_actual:
            pasos.append({
                "titulo": "Resolución de paréntesis internos",
                "explicacion": "Primero se resuelven las sumas o restas agrupadas dentro de paréntesis.",
                "latex": f"{latex_actual} = {_latex_basica(tras_par)}",
            })
            expr_actual = tras_par
            latex_actual = _latex_basica(expr_actual)
    except Exception:
        pass

    # 2. Potencias y raíces
    try:
        tras_pot = _evaluar_subpaso_basico(expr_actual, "potencias_raices")
        if _latex_basica(tras_pot) != latex_actual:
            pasos.append({
                "titulo": "Cálculo de potencias y raíces",
                "explicacion": "Se evalúan las potencias y raíces cuadradas/cúbicas antes de multiplicar o dividir.",
                "latex": f"{latex_actual} = {_latex_basica(tras_pot)}",
            })
            expr_actual = tras_pot
            latex_actual = _latex_basica(expr_actual)
    except Exception:
        pass

    # 3. Multiplicaciones y divisiones
    try:
        tras_mul = _evaluar_subpaso_basico(expr_actual, "mult_div")
        if _latex_basica(tras_mul) != latex_actual:
            pasos.append({
                "titulo": "Multiplicaciones y divisiones",
                "explicacion": "Se realizan productos y cocientes de izquierda a derecha.",
                "latex": f"{latex_actual} = {_latex_basica(tras_mul)}",
            })
            expr_actual = tras_mul
            latex_actual = _latex_basica(expr_actual)
    except Exception:
        pass

    # 4. Simplificación exacta final
    expr_eval = parsear_expresion(expr_str, evaluate=True)
    simplificada = sp.simplify(expr_eval)
    latex_exacto = sp.latex(simplificada)

    if latex_exacto != latex_actual:
        pasos.append({
            "titulo": "Sumas, restas y simplificación exacta",
            "explicacion": "Se agrupan los términos restantes para obtener el valor exacto.",
            "latex": f"{latex_actual} = {latex_exacto}",
        })

    # 5. Aproximación decimal si es numérica y no entera
    if simplificada.is_number and not simplificada.is_Integer:
        valor_dec = sp.N(simplificada, 8)
        dec_str = f"{float(valor_dec):.6f}".rstrip("0").rstrip(".")
        pasos.append({
            "titulo": "Forma decimal aproximada",
            "explicacion": "Equivalente decimal del resultado exacto (6 cifras decimales).",
            "latex": rf"{latex_exacto} \approx {dec_str}",
        })
        resultado_final = rf"{latex_exacto} \approx {dec_str}"
    else:
        resultado_final = latex_exacto

    return {
        "tipo": "basica",
        "expresion_sympy": limpiar_expresion_texto(expr_str),
        "problema_latex": _latex_basica(parsear_expresion(expr_str, evaluate=False)),
        "resultado_latex": resultado_final,
        "pasos": pasos,
    }


def _pasos_termino_laplace_directa(term: sp.Expr, idx: int) -> tuple[sp.Expr, list[dict]]:
    """Genera pasos detallados con sustitución explícita de parámetros para un término."""
    coef, base = term.as_independent(t, as_Add=False)
    pasos_term = []

    def _bloque_coef(trans_base: sp.Expr, trans_total: sp.Expr) -> str:
        if coef == 1:
            return rf"\mathcal{{L}}\left\{{{sp.latex(term)}\right\}} = {sp.latex(trans_total)}"
        return (
            rf"{sp.latex(coef)} \cdot \left({sp.latex(trans_base)}\right) = {sp.latex(trans_total)}"
        )

    # Caso 1: Constante pura
    if base == 1:
        trans_base = 1 / s
        trans_total = sp.simplify(coef * trans_base)
        pasos_term.append({
            "titulo": f"Término {idx}: Transformada de una constante",
            "explicacion": f"Aplicamos la fórmula para constante con c = {coef}.",
            "latex": (
                rf"\mathcal{{L}}\{{c\}} = \frac{{c}}{{s}} \implies "
                rf"\mathcal{{L}}\left\{{{sp.latex(term)}\right\}} = {sp.latex(trans_total)}"
            ),
        })
        return trans_total, pasos_term

    # Caso 2: Potencia t^n (entero no negativo)
    if base == t or (base.is_Pow and base.base == t and base.exp.is_integer and base.exp >= 0):
        n = sp.Integer(1) if base == t else base.exp
        fact_n = sp.factorial(n)
        trans_base = fact_n / s ** (n + 1)
        trans_total = sp.simplify(coef * trans_base)
        pasos_term.append({
            "titulo": f"Término {idx}: Transformada de potencia (n = {n})",
            "explicacion": f"Identificamos n = {n}, calculamos {n}! = {fact_n} y sustituimos en la fórmula de potencias.",
            "latex": (
                rf"\mathcal{{L}}\{{t^n\}} = \frac{{n!}}{{s^{{n+1}}}} \implies "
                rf"\mathcal{{L}}\left\{{{sp.latex(base)}\right\}} = \frac{{{n}!}}{{s^{{{n}+1}}}} = {sp.latex(trans_base)}"
            ),
        })
        if coef != 1:
            pasos_term.append({
                "titulo": f"Término {idx}: Multiplicación por coeficiente constante",
                "explicacion": "Multiplicamos la transformada obtenida por la constante extraída.",
                "latex": _bloque_coef(trans_base, trans_total),
            })
        return trans_total, pasos_term

    # Caso 3: Exponencial e^(at)
    if base.func == sp.exp:
        a = _coef_lineal(base.args[0], t)
        if a is not None:
            trans_base = 1 / (s - a)
            trans_total = sp.simplify(coef * trans_base)
            pasos_term.append({
                "titulo": f"Término {idx}: Transformada exponencial (a = {a})",
                "explicacion": f"Identificamos el parámetro a = {a} en e^(at) y sustituimos en 1/(s - a).",
                "latex": (
                    rf"\mathcal{{L}}\{{e^{{at}}\}} = \frac{{1}}{{s - a}} \implies "
                    rf"\mathcal{{L}}\left\{{{sp.latex(base)}\right\}} = \frac{{1}}{{s - ({sp.latex(a)})}} = {sp.latex(trans_base)}"
                ),
            })
            if coef != 1:
                pasos_term.append({
                    "titulo": f"Término {idx}: Multiplicación por coeficiente constante",
                    "explicacion": "Multiplicamos el resultado por la constante del término.",
                    "latex": _bloque_coef(trans_base, trans_total),
                })
            return trans_total, pasos_term

    # Caso 4: Trigonométricas e hiperbólicas
    if base.func in (sp.sin, sp.cos, sp.sinh, sp.cosh):
        k = _coef_lineal(base.args[0], t)
        if k is not None:
            k2 = sp.simplify(k**2)
            mapa = {
                sp.sin: ("del seno", r"\mathcal{L}\{\sin(kt)\} = \frac{k}{s^2 + k^2}", k / (s**2 + k2), "+"),
                sp.cos: ("del coseno", r"\mathcal{L}\{\cos(kt)\} = \frac{s}{s^2 + k^2}", s / (s**2 + k2), "+"),
                sp.sinh: ("del seno hiperbólico", r"\mathcal{L}\{\sinh(kt)\} = \frac{k}{s^2 - k^2}", k / (s**2 - k2), "-"),
                sp.cosh: ("del coseno hiperbólico", r"\mathcal{L}\{\cosh(kt)\} = \frac{s}{s^2 - k^2}", s / (s**2 - k2), "-"),
            }
            nombre, formula, trans_base, signo = mapa[base.func]
            num_latex = sp.latex(k) if base.func in (sp.sin, sp.sinh) else "s"
            trans_total = sp.simplify(coef * trans_base)
            pasos_term.append({
                "titulo": f"Término {idx}: Transformada {nombre} (k = {k})",
                "explicacion": f"Identificamos k = {k}, calculamos k² = {k2} y sustituimos en la fórmula de tabla.",
                "latex": (
                    rf"{formula} \implies "
                    rf"\mathcal{{L}}\left\{{{sp.latex(base)}\right\}} = "
                    rf"\frac{{{num_latex}}}{{s^2 {signo} ({sp.latex(k)})^2}} = {sp.latex(trans_base)}"
                ),
            })
            if coef != 1:
                pasos_term.append({
                    "titulo": f"Término {idx}: Multiplicación por coeficiente constante",
                    "explicacion": "Multiplicamos la transformada por el coeficiente del término.",
                    "latex": _bloque_coef(trans_base, trans_total),
                })
            return trans_total, pasos_term

    # Caso 5: Primer Teorema de Traslación e^(at) * f(t)
    if base.is_Mul:
        exp_factors = [arg for arg in base.args if arg.func == sp.exp]
        if len(exp_factors) == 1:
            a = _coef_lineal(exp_factors[0].args[0], t)
            if a is not None:
                f_rest = sp.simplify(base / exp_factors[0])
                F_sin_tras = sp.laplace_transform(f_rest, t, s, noconds=True)
                if not isinstance(F_sin_tras, sp.LaplaceTransform):
                    trans_base = sp.simplify(F_sin_tras.subs(s, s - a))
                    trans_total = sp.simplify(coef * trans_base)
                    pasos_term.append({
                        "titulo": f"Término {idx}: Primer Teorema de Traslación (a = {a})",
                        "explicacion": f"Primero calculamos F(s) = L{{f(t)}} sin la exponencial, y luego desplazamos s → s - ({a}).",
                        "latex": (
                            rf"\mathcal{{L}}\{{e^{{at}} f(t)\}} = F(s - a), \quad "
                            rf"F(s) = \mathcal{{L}}\left\{{{sp.latex(f_rest)}\right\}} = {sp.latex(F_sin_tras)}"
                        ),
                    })
                    pasos_term.append({
                        "titulo": f"Término {idx}: Aplicación del desplazamiento s → {sp.latex(s - a)}",
                        "explicacion": "Sustituimos cada aparición de s por el argumento desplazado y aplicamos el coeficiente.",
                        "latex": (
                            rf"F({sp.latex(s - a)}) = {sp.latex(trans_base)} \implies "
                            rf"\mathcal{{L}}\left\{{{sp.latex(term)}\right\}} = {sp.latex(trans_total)}"
                        ),
                    })
                    return trans_total, pasos_term

        # Caso 6: Multiplicación por t^n -> (-1)^n d^n/ds^n F(s)
        t_factors = [
            arg for arg in base.args
            if arg == t or (arg.is_Pow and arg.base == t and arg.exp.is_integer and arg.exp >= 1)
        ]
        if len(t_factors) == 1:
            n = sp.Integer(1) if t_factors[0] == t else t_factors[0].exp
            f_rest = sp.simplify(base / t_factors[0])
            F_sin_t = sp.laplace_transform(f_rest, t, s, noconds=True)
            if not isinstance(F_sin_t, sp.LaplaceTransform):
                derivada = sp.simplify((-1) ** n * sp.diff(F_sin_t, s, int(n)))
                trans_total = sp.simplify(coef * derivada)
                orden_str = "" if n == 1 else f"^{{{n}}}"
                pasos_term.append({
                    "titulo": f"Término {idx}: Propiedad de derivada en s (multiplicación por t^{n})",
                    "explicacion": f"Calculamos F(s) de la función base y aplicamos (-1)^{n} por la derivada de orden {n} respecto a s.",
                    "latex": (
                        rf"\mathcal{{L}}\{{t^n f(t)\}} = (-1)^n \frac{{d^n}}{{ds^n}}F(s), \quad "
                        rf"F(s) = \mathcal{{L}}\left\{{{sp.latex(f_rest)}\right\}} = {sp.latex(F_sin_t)}"
                    ),
                })
                pasos_term.append({
                    "titulo": f"Término {idx}: Cálculo de la derivada",
                    "explicacion": "Derivamos respecto a s y multiplicamos por el coeficiente.",
                    "latex": (
                        rf"(-1)^{{{n}}}\frac{{d{orden_str}}}{{ds{orden_str}}}\left[{sp.latex(F_sin_t)}\right] = {sp.latex(derivada)} "
                        rf"\implies \mathcal{{L}}\left\{{{sp.latex(term)}\right\}} = {sp.latex(trans_total)}"
                    ),
                })
                return trans_total, pasos_term

    # Caso general / definición integral
    trans_base = sp.laplace_transform(base, t, s, noconds=True)
    if isinstance(trans_base, sp.LaplaceTransform):
        raise ValueError(
            f"No se pudo evaluar analíticamente la transformada de: {sp.latex(base)}"
        )
    trans_total = sp.simplify(coef * trans_base)
    pasos_term.append({
        "titulo": f"Término {idx}: Evaluación mediante tabla/definición integral",
        "explicacion": "Aplicamos la definición de la Transformada de Laplace al término.",
        "latex": (
            rf"\mathcal{{L}}\{{f(t)\}} = \int_{{0}}^{{\infty}} f(t)e^{{-st}}\,dt \implies "
            rf"\mathcal{{L}}\left\{{{sp.latex(term)}\right\}} = {sp.latex(trans_total)}"
        ),
    })
    return trans_total, pasos_term


def resolver_laplace_directa(expr_str: str) -> dict:
    expr = parsear_expresion(expr_str, evaluate=True)
    pasos = []

    problema_latex = rf"\mathcal{{L}}\left\{{{sp.latex(expr)}\right\}}"
    pasos.append({
        "titulo": "Planteamiento de la Transformada de Laplace",
        "explicacion": "Identificamos la función f(t) en el dominio del tiempo a transformar al dominio s.",
        "latex": problema_latex,
    })

    expr_trabajo = expr

    # Paso previo 1: Reducción de potencias o productos trigonométricos (ej. cos^2(2t), sin^2(3t))
    if _tiene_potencia_o_producto_trig(expr_trabajo):
        try:
            identidad = _identidad_trig_aplicada(expr_trabajo)
            reducida = sp.expand(TR8(TRpower(expr_trabajo)))
            if sp.latex(reducida) != sp.latex(expr_trabajo):
                pasos.append({
                    "titulo": "Aplicación de identidad trigonométrica",
                    "explicacion": "Reescribimos potencias o productos trigonométricos como sumas lineales para poder usar las tablas directas.",
                    "latex": (
                        rf"{identidad} \implies "
                        rf"\mathcal{{L}}\left\{{{sp.latex(expr_trabajo)}\right\}} = "
                        rf"\mathcal{{L}}\left\{{{sp.latex(reducida)}\right\}}"
                    ),
                })
                expr_trabajo = reducida
        except Exception:
            pass

    # Paso previo 2: Expansión algebraica (ej. (t + 2)^2 o 3*(t + e^t))
    expr_expandida = sp.expand(expr_trabajo)
    if expr_expandida != expr_trabajo and expr_expandida.is_Add:
        pasos.append({
            "titulo": "Expansión algebraica",
            "explicacion": "Desarrollamos productos y binomios para separar la expresión en términos independientes.",
            "latex": rf"\mathcal{{L}}\left\{{{sp.latex(expr_expandida)}\right\}}",
        })
        expr_trabajo = expr_expandida

    terminos = list(sp.Add.make_args(expr_trabajo))

    # Paso de linealidad
    if len(terminos) > 1 or (terminos[0].as_independent(t, as_Add=False)[0] != 1):
        partes_linealidad = []
        for idx, term in enumerate(terminos):
            coef, base = term.as_independent(t, as_Add=False)
            es_neg = bool(coef.is_negative)
            signo = ""
            if idx > 0:
                signo = " - " if es_neg else " + "
            elif es_neg:
                signo = "-"

            abs_coef = sp.Abs(coef)
            if abs_coef == 1:
                parte = rf"\mathcal{{L}}\left\{{{sp.latex(base)}\right\}}"
            else:
                parte = rf"{sp.latex(abs_coef)}\,\mathcal{{L}}\left\{{{sp.latex(base)}\right\}}"
            partes_linealidad.append(signo + parte)

        pasos.append({
            "titulo": "Propiedad de linealidad",
            "explicacion": "Separamos cada término y extraemos las constantes fuera del operador de Laplace.",
            "latex": "".join(partes_linealidad),
        })

    # Transformada detallada término por término
    resultados_parciales = []
    for i, term in enumerate(terminos, start=1):
        trans_term, pasos_term = _pasos_termino_laplace_directa(term, i)
        resultados_parciales.append(trans_term)
        pasos.extend(pasos_term)

    suma_separada = sp.Add(*resultados_parciales)
    combinada = sp.factor(sp.together(suma_separada))

    if len(resultados_parciales) > 1:
        pasos.append({
            "titulo": "Unión de resultados parciales",
            "explicacion": "Sumamos la transformada obtenida de cada término en el dominio s.",
            "latex": rf"F(s) = {sp.latex(suma_separada)}",
        })

    if sp.latex(combinada) != sp.latex(suma_separada):
        pasos.append({
            "titulo": "Forma simplificada con denominador común",
            "explicacion": "Agrupamos las fracciones en una sola expresión racional equivalente.",
            "latex": rf"F(s) = {sp.latex(suma_separada)} = {sp.latex(combinada)}",
        })
        resultado_latex = rf"F(s) = {sp.latex(suma_separada)} = {sp.latex(combinada)}"
    else:
        resultado_latex = rf"F(s) = {sp.latex(suma_separada)}"

    return {
        "tipo": "laplace_directa",
        "expresion_sympy": limpiar_expresion_texto(expr_str),
        "problema_latex": problema_latex,
        "resultado_latex": resultado_latex,
        "pasos": pasos,
    }


def _paso_completar_cuadrado(term: sp.Expr) -> str | None:
    """Si el denominador es cuadrático s^2 + bs + c (b != 0) irreducible, devuelve su forma completada en LaTeX."""
    num, den = sp.fraction(sp.together(term))
    try:
        poly = sp.Poly(den, s)
        if poly.degree() == 2:
            A, B, C = poly.nth(2), poly.nth(1), poly.nth(0)
            if A != 0 and B != 0:
                h = sp.simplify(B / (2 * A))
                k_val = sp.simplify(C / A - h**2)
                if k_val.is_positive:
                    signo_h = "+" if not bool(h.is_negative) else "-"
                    abs_h = sp.Abs(h)
                    factor_a = "" if A == 1 else f"{sp.latex(A)}"
                    return (
                        rf"{sp.latex(den)} = {factor_a}\left[(s {signo_h} {sp.latex(abs_h)})^2 + {sp.latex(k_val)}\right]"
                    )
    except Exception:
        pass
    return None


def _regla_inversa_descripcion(term: sp.Expr) -> tuple[str, str]:
    """Identifica la fórmula inversa principal aplicable al término."""
    num, den = sp.fraction(sp.together(term))
    if den == s:
        return "Constante", r"\mathcal{L}^{-1}\left\{\frac{1}{s}\right\} = 1"
    if den.is_Pow and den.base == s and den.exp.is_integer and den.exp >= 2:
        n = den.exp - 1
        return f"Potencia (n = {n})", r"\mathcal{L}^{-1}\left\{\frac{n!}{s^{n+1}}\right\} = t^n"
    try:
        p = sp.Poly(den, s)
        if p.degree() == 1:
            return "Exponencial", r"\mathcal{L}^{-1}\left\{\frac{1}{s - a}\right\} = e^{at}"
        if p.degree() == 2 and p.nth(1) == 0:
            c = sp.simplify(p.nth(0) / p.nth(2))
            if c.is_positive:
                if num.has(s):
                    return "Coseno", r"\mathcal{L}^{-1}\left\{\frac{s}{s^2 + k^2}\right\} = \cos(kt)"
                return "Seno", r"\mathcal{L}^{-1}\left\{\frac{k}{s^2 + k^2}\right\} = \sin(kt)"
            if c.is_negative:
                if num.has(s):
                    return "Coseno hiperbólico", r"\mathcal{L}^{-1}\left\{\frac{s}{s^2 - k^2}\right\} = \cosh(kt)"
                return "Seno hiperbólico", r"\mathcal{L}^{-1}\left\{\frac{k}{s^2 - k^2}\right\} = \sinh(kt)"
        if p.degree() == 2 and p.nth(1) != 0:
            return "Traslación inversa (cuadrática)", r"\mathcal{L}^{-1}\{F(s - a)\} = e^{at}f(t)"
    except Exception:
        pass
    if den.is_Pow and den.exp.is_integer and den.exp >= 2:
        return "Traslación de potencia", r"\mathcal{L}^{-1}\left\{\frac{n!}{(s - a)^{n+1}}\right\} = t^n e^{at}"
    return "Tabla de transformadas inversas", r"\mathcal{L}^{-1}\{F(s)\} = f(t)"


def resolver_laplace_inversa(expr_str: str) -> dict:
    expr = parsear_expresion(expr_str, evaluate=True)
    pasos = []

    problema_latex = rf"\mathcal{{L}}^{{-1}}\left\{{{sp.latex(expr)}\right\}}"
    pasos.append({
        "titulo": "Planteamiento de la Transformada Inversa",
        "explicacion": "Buscamos la función f(t) en el dominio del tiempo correspondiente a F(s).",
        "latex": problema_latex,
    })

    # Factorización y fracciones parciales
    try:
        parciales = sp.apart(expr, s)
    except Exception:
        parciales = expr

    if sp.latex(parciales) != sp.latex(expr):
        pasos.append({
            "titulo": "Descomposición en fracciones parciales",
            "explicacion": "Separamos F(s) en fracciones simples para identificar cada fórmula inversa directa.",
            "latex": rf"\mathcal{{L}}^{{-1}}\left\{{{sp.latex(parciales)}\right\}}",
        })
        expr_trabajo = parciales
    else:
        expr_trabajo = expr

    terminos = list(sp.Add.make_args(expr_trabajo))
    resultados_parciales = []

    for i, term in enumerate(terminos, start=1):
        completado = _paso_completar_cuadrado(term)
        if completado:
            pasos.append({
                "titulo": f"Término {i}: Completar el cuadrado en el denominador",
                "explicacion": "Reescribimos el trinomio cuadrático para aplicar el primer teorema de traslación inversa.",
                "latex": completado,
            })

        nombre_regla, formula_regla = _regla_inversa_descripcion(term)
        inv = sp.inverse_laplace_transform(term, s, t)
        inv = inv.subs(sp.Heaviside(t), 1)
        inv = sp.simplify(inv)

        if isinstance(inv, sp.InverseLaplaceTransform):
            raise ValueError(
                f"No se pudo calcular la transformada inversa de: {sp.latex(term)}"
            )

        resultados_parciales.append(inv)
        pasos.append({
            "titulo": f"Término {i}: Inversa ({nombre_regla})",
            "explicacion": "Ajustamos constantes y aplicamos la fórmula inversa correspondiente.",
            "latex": (
                rf"{formula_regla} \implies "
                rf"\mathcal{{L}}^{{-1}}\left\{{{sp.latex(term)}\right\}} = {sp.latex(inv)}"
            ),
        })

    resultado_final = sp.simplify(sp.Add(*resultados_parciales))
    pasos.append({
        "titulo": "Solución final en el dominio del tiempo",
        "explicacion": "Sumamos los resultados parciales para obtener f(t) (válida para t ≥ 0).",
        "latex": rf"f(t) = {sp.latex(resultado_final)}",
    })

    return {
        "tipo": "laplace_inversa",
        "expresion_sympy": limpiar_expresion_texto(expr_str),
        "problema_latex": problema_latex,
        "resultado_latex": rf"f(t) = {sp.latex(resultado_final)}",
        "pasos": pasos,
    }


def resolver_problema(expr_str: str, tipo: str) -> dict:
    if tipo == "laplace_directa":
        return resolver_laplace_directa(expr_str)
    if tipo == "laplace_inversa":
        return resolver_laplace_inversa(expr_str)
    return resolver_basica(expr_str)