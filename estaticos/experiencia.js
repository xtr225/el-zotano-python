"use strict";
(() => {
  const filtros = document.getElementById("filtros-catalogo");
  if (filtros) {
    const movil = matchMedia("(max-width: 600px)");
    filtros.open = !movil.matches;
    movil.addEventListener("change", () => { filtros.open = !movil.matches; });
  }

  const lista = document.getElementById("modelos-seleccionados");
  if (lista) {
    const nombres = new Map(Array.from(document.querySelectorAll("[data-agregar]")).map(b => [b.dataset.agregar, b.dataset.nombre]));
    let elegidos = [];
    const mostrar = () => {
      lista.replaceChildren();
      elegidos.forEach(id => {
        const fila = document.createElement("li");
        const nombre = document.createElement("a");
        nombre.href = `/trajes/${encodeURIComponent(id)}`;
        nombre.textContent = nombres.get(id) || id.toUpperCase();
        const quitar = document.createElement("button");
        quitar.type = "button"; quitar.textContent = "Quitar";
        quitar.setAttribute("aria-label", `Quitar ${nombre.textContent} de la selección`);
        quitar.addEventListener("click", () => window.dispatchEvent(new CustomEvent("zotano:quitar-modelo", {detail:id})));
        fila.append(nombre,quitar); lista.append(fila);
      });
    };
    window.addEventListener("zotano:seleccion", e => { elegidos = e.detail; mostrar(); });
    window.dispatchEvent(new Event("zotano:solicitar-seleccion"));
    fetch("/api/catalogo").then(r => r.ok ? r.json() : null).then(datos => {
      if (!datos) return;
      datos.referencias.forEach(r => nombres.set(r.identificador_local,r.nombre)); mostrar();
    }).catch(() => { /* Las referencias siguen disponibles como identificadores. */ });
  }

  const form = document.getElementById("formulario-cotizacion");
  if (form) {
    const resumen = document.getElementById("resumen-modelos");
    const textoFecha = valor => {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(valor)) return "Por definir";
      const fecha = new Date(`${valor}T12:00:00`);
      return Number.isNaN(fecha.getTime()) ? "Por definir" : fecha.toLocaleDateString("es-PE");
    };
    const actualizar = () => {
      if (!resumen) return;
      resumen.replaceChildren();
      let total = 0, cantidadesValidas = true, modelosCompletos = true;
      form.querySelectorAll(".modelo-consulta").forEach((fila,n) => {
        const traje = fila.querySelector('select[name^="referencia"]');
        const talla = fila.querySelector('input[name^="talla"]');
        const cantidad = fila.querySelector('input[name^="cantidad"]');
        const valida = cantidad.validity.valid && cantidad.value !== "";
        if (valida) total += Number(cantidad.value); else cantidadesValidas = false;
        modelosCompletos = modelosCompletos && Boolean(traje.value && talla.value.trim() && valida);
        const item = document.createElement("li"), nombre = document.createElement("strong"), detalle = document.createElement("span");
        nombre.textContent = traje.value ? traje.selectedOptions[0].textContent : `Modelo ${n+1}: por elegir`;
        detalle.textContent = `${valida ? cantidad.value : "Revisar cantidad"} traje(s) · ${talla.value.trim() || "Tallas por definir"}`;
        item.append(nombre,detalle); resumen.append(item);
      });
      document.getElementById("resumen-total").textContent = cantidadesValidas ? String(total) : "Por completar";
      const servicio = form.querySelector("#servicio");
      const evento = form.querySelector("#fecha");
      document.getElementById("resumen-servicio").textContent = servicio.value ? servicio.selectedOptions[0].textContent : "Por elegir";
      document.getElementById("resumen-fecha").textContent = textoFecha(evento.value);
      document.getElementById("resumen-ciudad").textContent = form.querySelector("#ciudad").value.trim() || "Por definir";
      const recojo = form.querySelector("#recojo"), devolucion = form.querySelector("#devolucion");
      if (evento.value) { recojo.max = evento.value; devolucion.min = evento.value; }
      else { recojo.removeAttribute("max"); devolucion.min = evento.min; }
      const eventoCompleto = Boolean(servicio.value && (servicio.value === "venta" || evento.value) && (servicio.value !== "alquiler" || (recojo.value && devolucion.value)));
      const entregaCompleta = Boolean(form.querySelector("#ciudad").value.trim() && form.querySelector("#entrega").value);
      const estados = [modelosCompletos,eventoCompleto,entregaCompleta];
      const actual = estados.every(Boolean) ? 2 : estados.findIndex(v => !v);
      document.querySelectorAll("[data-paso]").forEach((paso,n) => {
        paso.classList.toggle("paso-completo",estados[n]);
        if (n === actual) paso.setAttribute("aria-current","step"); else paso.removeAttribute("aria-current");
      });
      const completos = estados.filter(Boolean).length;
      document.getElementById("estado-resumen").textContent = `${completos} de 3 secciones completadas. Revisa los datos antes de continuar.`;
    };
    form.addEventListener("input",actualizar); form.addEventListener("change",actualizar); actualizar();
    const errores = document.querySelector(".errores");
    if (errores) { errores.tabIndex = -1; errores.focus(); }
  }
})();
