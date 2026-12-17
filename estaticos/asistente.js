"use strict";
(() => {
  const dialogo = document.getElementById("chat-dialog");
  if (!dialogo || typeof dialogo.showModal !== "function") return;
  const conversacion = document.getElementById("chat-conversacion");
  const formulario = document.getElementById("chat-formulario");
  const entrada = document.getElementById("chat-mensaje");
  const opciones = document.getElementById("chat-opciones");
  const estado = document.getElementById("chat-estado");
  const enviarBoton = formulario.querySelector('button[type="submit"]');
  let contexto = dialogo.dataset.referencia ? {referencia:dialogo.dataset.referencia} : {};
  let origen, pendiente = false;
  const burbuja = (texto,clase) => {
    const bloque = document.createElement("div"), parrafo = document.createElement("p");
    bloque.className = `chat-mensaje ${clase}`; parrafo.textContent = texto;
    bloque.append(parrafo); conversacion.append(bloque); return bloque;
  };
  const enlaceSeguro = url => typeof url === "string" && ((url.startsWith("/") && !url.startsWith("//")) || /^https:\/\/(wa\.me|maps\.google\.com)\//.test(url));
  const responder = async mensaje => {
    if (pendiente || !mensaje.trim()) return;
    pendiente = true; enviarBoton.disabled = true; opciones.setAttribute("aria-busy","true");
    burbuja(mensaje,"chat-usuario"); entrada.value = "";
    estado.textContent = "Preparando la orientación…";
    conversacion.scrollTop = conversacion.scrollHeight;
    const cancelar = new AbortController();
    const limite = setTimeout(() => cancelar.abort(),12000);
    try {
      const respuesta = await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({mensaje,contexto}),signal:cancelar.signal});
      const datos = await respuesta.json();
      if (!respuesta.ok) throw new Error(datos.error || "No se pudo responder.");
      contexto = datos.contexto || {};
      const bloque = burbuja(datos.texto,"chat-bot");
      (datos.modelos || []).forEach(modelo => {
        if (!enlaceSeguro(modelo.url) || !modelo.imagen.startsWith("/estaticos/")) return;
        const enlace = document.createElement("a"), foto = document.createElement("img"), nombre = document.createElement("span");
        enlace.className = "asistente-modelo"; enlace.href = modelo.url;
        foto.src = modelo.imagen; foto.alt = modelo.nombre; foto.width = 60; foto.height = 78;
        nombre.textContent = modelo.nombre; enlace.append(foto,nombre); bloque.append(enlace);
      });
      (datos.enlaces || []).forEach(item => {
        if (!enlaceSeguro(item.url)) return;
        const enlace = document.createElement("a"); enlace.className = "chat-enlace";
        enlace.href = item.url; enlace.textContent = item.texto;
        if (item.url.startsWith("https:")) { enlace.target = "_blank"; enlace.rel = "noopener noreferrer"; }
        bloque.append(enlace);
      });
      opciones.replaceChildren();
      (datos.opciones || []).slice(0,5).forEach(texto => {
        const boton = document.createElement("button"); boton.type = "button";
        boton.textContent = texto; boton.dataset.chatMensaje = texto; opciones.append(boton);
      });
      estado.textContent = "";
    } catch {
      burbuja("No pudimos obtener una respuesta. Puedes intentarlo de nuevo o usar el enlace a WhatsApp para conversar con el negocio.","chat-bot");
      estado.textContent = "La consulta no se pudo completar. Vuelve a intentarlo cuando tengas conexión.";
    } finally {
      clearTimeout(limite); pendiente = false; enviarBoton.disabled = false; opciones.removeAttribute("aria-busy");
      conversacion.scrollTop = conversacion.scrollHeight; entrada.focus();
    }
  };
  document.querySelectorAll("[data-abrir-chat]").forEach(enlace => enlace.addEventListener("click",evento => {
    if (evento.ctrlKey || evento.metaKey || evento.shiftKey || evento.altKey) return;
    evento.preventDefault(); origen = enlace; if (!dialogo.open) dialogo.showModal(); entrada.focus();
  }));
  document.getElementById("chat-cerrar").addEventListener("click",() => dialogo.close());
  dialogo.addEventListener("close",() => { if (origen) origen.focus(); });
  formulario.addEventListener("submit",evento => { evento.preventDefault(); responder(entrada.value.trim()); });
  opciones.addEventListener("click",evento => { const boton = evento.target.closest("[data-chat-mensaje]"); if (boton) responder(boton.dataset.chatMensaje); });
})();
