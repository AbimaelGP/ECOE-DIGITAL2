# components/abrir_pdf_pestana.py
"""
Abre el PDF de un caso en una pestaña nueva, con el visor de PDF del navegador
(desde ahí se puede imprimir o descargar).

Por qué en dos partes:
Los navegadores bloquean las pestañas que se abren sin un clic del usuario, y el
PDF tarda unos segundos en generarse. Por eso:
  1) instalar_apertura_en_clic(prefijo_key): al hacer clic en un botón cuya key
     empieza con `prefijo_key`, se abre de inmediato una pestaña en blanco con
     el texto "Generando PDF…" (cuenta como clic del usuario, no la bloquean).
  2) mostrar_pdf_en_pestana(pdf_bytes, ...): cuando el PDF ya está listo, se
     carga en esa misma pestaña. Si la pestaña no existe (se cerró o el
     navegador la bloqueó), se intenta abrir una nueva y, si tampoco se puede,
     aparece un enlace "Abrir PDF".
"""
import base64
import json
import time

import streamlit as st
import streamlit.components.v1 as components


def instalar_apertura_en_clic(prefijo_key):
    """Llamar una vez en la pantalla donde están los botones (antes o después de dibujarlos)."""
    selector = json.dumps(f'[class*="st-key-{prefijo_key}"] button')
    # El script se inserta en la página principal (no en el iframe) para que la
    # pestaña se abra dentro del mismo clic del usuario.
    codigo = f"""
(function () {{
  var marca = "__ecoePdfClic_" + {json.dumps(prefijo_key)};
  if (window[marca]) return;
  window[marca] = true;
  document.addEventListener("click", function (ev) {{
    var boton = ev.target && ev.target.closest && ev.target.closest({selector});
    if (!boton || boton.disabled) return;
    var w = window.open("", "_blank");
    if (!w) return;
    try {{
      w.document.write('<!DOCTYPE html><html><head><meta charset="utf-8"><title>Generando PDF…</title></head>'
        + '<body style="font-family:Arial,sans-serif;color:#303442;display:flex;align-items:center;'
        + 'justify-content:center;height:90vh;margin:0">Generando PDF del caso…</body></html>');
      w.document.close();
    }} catch (e) {{}}
    window.__ecoePdfPestana = w;
  }}, true);
}})();
"""
    components.html(
        "<script>(function(){var p=window.parent;"
        "if(p.document.getElementById('ecoe-pdf-' + " + json.dumps(prefijo_key) + "))return;"
        "var s=p.document.createElement('script');"
        "s.id='ecoe-pdf-' + " + json.dumps(prefijo_key) + ";"
        "s.text=" + json.dumps(codigo) + ";"
        "p.document.head.appendChild(s);})();</script>",
        height=0,
    )


def mostrar_pdf_en_pestana(pdf_bytes, titulo="Caso clínico"):
    """Carga el PDF en la pestaña abierta por el clic (o en una nueva)."""
    datos = base64.b64encode(pdf_bytes).decode("ascii")
    # `nonce` hace que el script vuelva a ejecutarse aunque se abra el mismo caso dos veces
    nonce = time.time()
    components.html(
        f"""
<div id="respaldo" style="display:none;font-family:Arial,sans-serif;font-size:14px">
  El navegador bloqueó la pestaña nueva. <a id="enlace" href="#" target="_blank">Abrir PDF</a>
</div>
<script>
(function () {{
  /* {nonce} */
  var p = window.parent;
  var b = atob({json.dumps(datos)});
  var bytes = new Uint8Array(b.length);
  for (var i = 0; i < b.length; i++) bytes[i] = b.charCodeAt(i);
  var url = p.URL.createObjectURL(new p.Blob([bytes], {{type: "application/pdf"}}));
  var w = p.__ecoePdfPestana;
  p.__ecoePdfPestana = null;
  if (!w || w.closed) w = p.open("", "_blank");
  if (w) {{
    try {{
      w.document.open();
      w.document.write('<!DOCTYPE html><html><head><meta charset="utf-8"><title>'
        + {json.dumps(titulo)}.replace(/</g, "&lt;") + '</title></head>'
        + '<body style="margin:0;overflow:hidden">'
        + '<iframe src="' + url + '" style="border:0;width:100vw;height:100vh"></iframe></body></html>');
      w.document.close();
      return;
    }} catch (e) {{
      try {{ w.location.href = url; return; }} catch (e2) {{}}
    }}
  }}
  var r = document.getElementById("respaldo");
  document.getElementById("enlace").href = url;
  r.style.display = "block";
}})();
</script>
""",
        height=30,
    )


def mostrar_error_en_pestana(mensaje):
    """Si falla la generación, avisa en la pestaña que ya se había abierto."""
    components.html(
        f"""<script>
(function () {{
  /* {time.time()} */
  var w = window.parent.__ecoePdfPestana;
  window.parent.__ecoePdfPestana = null;
  if (w && !w.closed) {{
    try {{
      w.document.body.textContent = {json.dumps(mensaje)};
    }} catch (e) {{}}
  }}
}})();
</script>""",
        height=0,
    )
