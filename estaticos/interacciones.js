"use strict";

document.documentElement.classList.add("js");

// Compatibilidad con enlaces guardados del antiguo inicio de una sola página.
if (location.pathname === "/" || location.pathname === "/index.html") {
  const destinos = {"#servicios":"/servicios", "#especialidades":"/danzas", "#nosotros":"/nosotros", "#album":"/galeria", "#contacto":"/contacto", "#preguntas":"/preguntas", "#como-pedir":"/como-alquilar"};
  if (destinos[location.hash]) location.replace(destinos[location.hash]);
}

// Navegacion adaptable con teclado y cierre al elegir un enlace.
const menu = document.getElementById("menu-toggle");
const enlacesMenu = document.getElementById("nav-links");
if (menu && enlacesMenu) {
  const cerrarMenu = () => {
    enlacesMenu.classList.remove("abierto");
    menu.setAttribute("aria-expanded", "false");
    menu.setAttribute("aria-label", "Abrir menú");
  };
  menu.addEventListener("click", () => {
    const abierto = enlacesMenu.classList.toggle("abierto");
    menu.setAttribute("aria-expanded", String(abierto));
    menu.setAttribute("aria-label", abierto ? "Cerrar menú" : "Abrir menú");
  });
  enlacesMenu.addEventListener("click", (evento) => {
    if (evento.target.closest("a")) cerrarMenu();
  });
  document.addEventListener("click", (evento) => {
    if (!document.getElementById("encabezado").contains(evento.target)) cerrarMenu();
  });
  document.addEventListener("keydown", (evento) => {
    if (evento.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
      cerrarMenu();
      menu.focus();
    }
  });
  window.matchMedia("(min-width: 1081px)").addEventListener("change", cerrarMenu);
}

// Visor de fotografias. Los enlaces a los archivos siguen disponibles sin JS.
const visor = document.getElementById("visor-imagen");
const enlacesImagen = Array.from(document.querySelectorAll("[data-ampliar]"));
if (visor && typeof visor.showModal === "function" && enlacesImagen.length) {
  const foto = document.getElementById("visor-foto");
  const titulo = document.getElementById("visor-titulo");
  const contador = document.getElementById("visor-contador");
  const anterior = document.getElementById("visor-anterior");
  const siguiente = document.getElementById("visor-siguiente");
  let actual = 0;
  let origen;
  const mostrar = (indice) => {
    actual = Math.max(0, Math.min(enlacesImagen.length - 1, indice));
    const enlace = enlacesImagen[actual];
    foto.src = enlace.href;
    foto.alt = enlace.dataset.titulo || "Fotografía de El Zótano";
    titulo.textContent = foto.alt;
    contador.textContent = `${actual + 1} de ${enlacesImagen.length}`;
    anterior.disabled = actual === 0;
    siguiente.disabled = actual === enlacesImagen.length - 1;
  };
  enlacesImagen.forEach((enlace, indice) => enlace.addEventListener("click", (evento) => {
    if (evento.ctrlKey || evento.metaKey || evento.shiftKey || evento.altKey) return;
    evento.preventDefault();
    origen = enlace;
    mostrar(indice);
    visor.showModal();
  }));
  document.getElementById("cerrar-visor").addEventListener("click", () => visor.close());
  anterior.addEventListener("click", () => mostrar(actual - 1));
  siguiente.addEventListener("click", () => mostrar(actual + 1));
  visor.addEventListener("keydown", (evento) => {
    if (evento.key === "ArrowLeft") { evento.preventDefault(); mostrar(actual - 1); }
    if (evento.key === "ArrowRight") { evento.preventDefault(); mostrar(actual + 1); }
  });
  visor.addEventListener("click", (evento) => {
    const limite = visor.getBoundingClientRect();
    if (evento.target === visor && (evento.clientX < limite.left || evento.clientX > limite.right || evento.clientY < limite.top || evento.clientY > limite.bottom)) visor.close();
  });
  visor.addEventListener("close", () => { if (origen) origen.focus(); });
}

// Album desplazable; sin movimiento automatico que interrumpa la lectura.
const pista = document.getElementById("album-pista");
if (pista) {
  const anterior = document.querySelector('[data-album="anterior"]');
  const siguiente = document.querySelector('[data-album="siguiente"]');
  const movimiento = window.matchMedia("(prefers-reduced-motion: reduce)");
  const actualizar = () => {
    anterior.disabled = pista.scrollLeft < 2;
    siguiente.disabled = pista.scrollLeft + pista.clientWidth >= pista.scrollWidth - 2;
  };
  const desplazar = (direccion) => {
    const tarjeta = pista.querySelector(".album-item");
    pista.scrollBy({left: direccion * (tarjeta.getBoundingClientRect().width + 20), behavior: movimiento.matches ? "instant" : "smooth"});
  };
  anterior.addEventListener("click", () => desplazar(-1));
  siguiente.addEventListener("click", () => desplazar(1));
  pista.addEventListener("scroll", actualizar, {passive: true});
  window.addEventListener("resize", actualizar);
  actualizar();
}

// Particulas de la portada, pausadas fuera de pantalla o con movimiento reducido.
const lienzo = document.getElementById("sparkle-canvas");
if (lienzo) {
  const contexto = lienzo.getContext("2d");
  const reducirMovimiento = window.matchMedia("(prefers-reduced-motion: reduce)");
  let ancho = 0;
  let alto = 0;
  let visible = true;
  let fotograma = 0;
  let particulas = [];
  const preparar = () => {
    ancho = lienzo.parentElement.clientWidth;
    alto = lienzo.parentElement.clientHeight;
    const escala = Math.min(window.devicePixelRatio || 1, 1.5);
    lienzo.width = ancho * escala;
    lienzo.height = alto * escala;
    contexto.setTransform(escala, 0, 0, escala, 0, 0);
    const apariencia = getComputedStyle(lienzo);
    contexto.fillStyle = apariencia.getPropertyValue("--particula-color").trim();
    contexto.shadowColor = apariencia.getPropertyValue("--particula-sombra").trim();
    contexto.shadowBlur = parseFloat(apariencia.getPropertyValue("--particula-desenfoque"));
    particulas = Array.from({length: ancho < 600 ? 20 : 45}, () => ({x: Math.random() * ancho, y: Math.random() * alto, radio: .6 + Math.random() * 1.5, fase: Math.random() * 7, velocidad: .07 + Math.random() * .12}));
  };
  const puedeAnimar = () => visible && !document.hidden && !reducirMovimiento.matches;
  const dibujar = (tiempo) => {
    if (!puedeAnimar()) { fotograma = 0; return; }
    contexto.clearRect(0, 0, ancho, alto);
    particulas.forEach((p) => {
      p.y = (p.y - p.velocidad + alto) % alto;
      contexto.globalAlpha = .25 + .45 * (1 + Math.sin(tiempo / 1200 + p.fase)) / 2;
      contexto.beginPath(); contexto.arc(p.x, p.y, p.radio, 0, Math.PI * 2); contexto.fill();
    });
    fotograma = requestAnimationFrame(dibujar);
  };
  const actualizarAnimacion = () => {
    if (!puedeAnimar() && fotograma) { cancelAnimationFrame(fotograma); fotograma = 0; }
    if (puedeAnimar() && !fotograma) fotograma = requestAnimationFrame(dibujar);
  };
  if (contexto) {
    preparar();
    new IntersectionObserver((entradas) => { visible = entradas[0].isIntersecting; actualizarAnimacion(); }).observe(lienzo.parentElement);
    document.addEventListener("visibilitychange", actualizarAnimacion);
    reducirMovimiento.addEventListener("change", actualizarAnimacion);
    window.addEventListener("resize", preparar);
    actualizarAnimacion();
  }
}

// La validacion definitiva se realiza en Python, tambien sin JavaScript.
const servicio = document.getElementById("servicio");
const fecha = document.getElementById("fecha");
if (servicio && fecha) {
  const actualizarFecha = () => {
    fecha.required = ["alquiler", "confeccion"].includes(servicio.value);
    const alquiler = document.getElementById("fechas-alquiler");
    if (alquiler) {
      alquiler.hidden = servicio.value !== "alquiler";
      alquiler.disabled = servicio.value !== "alquiler";
      alquiler.querySelectorAll("input").forEach((campo) => { campo.required = servicio.value === "alquiler"; });
    }
  };
  servicio.addEventListener("change", actualizarFecha);
  actualizarFecha();
}

// Solo se conservan referencias de modelos en este navegador, nunca datos del evento.
const claveLista = "el-zotano-modelos-v1";
let seleccion = [];
try {
  const guardada = JSON.parse(localStorage.getItem(claveLista) || "[]");
  if (Array.isArray(guardada)) seleccion = [...new Set(guardada.filter((id) => typeof id === "string" && /^ref-\d{3,9}$/.test(id)))].slice(0, 12);
} catch { /* La selección sigue disponible en esta página si el almacenamiento está desactivado. */ }
const botonesAgregar = Array.from(document.querySelectorAll("[data-agregar]"));
const guardarSeleccion = () => {
  try { localStorage.setItem(claveLista, JSON.stringify(seleccion)); } catch { /* Sin persistencia entre páginas. */ }
};
const actualizarLista = () => {
  document.querySelectorAll('a[href^="/cotizar"]').forEach((enlace) => {
    const destino = new URL(enlace.getAttribute("href"), location.origin);
    if (destino.pathname !== "/cotizar" || destino.searchParams.has("referencia")) return;
    if (seleccion.length) destino.searchParams.set("seleccion", seleccion.join(","));
    else destino.searchParams.delete("seleccion");
    enlace.href = destino.pathname + destino.search;
  });
  document.querySelectorAll("[data-total-modelos]").forEach((contador) => {
    contador.textContent = String(seleccion.length);
    contador.hidden = seleccion.length === 0;
  });
  botonesAgregar.forEach((boton) => {
    const elegido = seleccion.includes(boton.dataset.agregar);
    boton.hidden = false;
    boton.textContent = elegido ? "✓ En mi cotización · Quitar" : "+ Agregar a mi cotización";
    boton.setAttribute("aria-pressed", String(elegido));
    boton.setAttribute("aria-label", `${elegido ? "Quitar" : "Agregar"} ${boton.dataset.nombre} ${elegido ? "de" : "a"} mi cotización`);
  });
  window.dispatchEvent(new CustomEvent("zotano:seleccion", {detail:seleccion.slice()}));
  const barra = document.getElementById("lista-catalogo");
  if (barra) barra.hidden = seleccion.length === 0;
};
botonesAgregar.forEach((boton) => boton.addEventListener("click", () => {
  const id = boton.dataset.agregar;
  const elegido = seleccion.includes(id);
  let aviso;
  if (elegido) {
    seleccion = seleccion.filter((valor) => valor !== id);
    aviso = `${boton.dataset.nombre} se quitó de tu cotización.`;
  } else if (seleccion.length >= 12) {
    aviso = "Puedes reunir hasta 12 modelos. Revisa tu cotización para cambiar la selección.";
  } else {
    seleccion.push(id);
    aviso = `${boton.dataset.nombre} añadido. ${seleccion.length} modelos en tu cotización.`;
  }
  guardarSeleccion(); actualizarLista();
  document.querySelectorAll(".estado-lista").forEach((estado) => { estado.textContent = aviso; });
}));
const vaciarLista = document.getElementById("vaciar-lista");
if (vaciarLista) vaciarLista.addEventListener("click", () => { seleccion = []; guardarSeleccion(); actualizarLista(); });
const formularioGrupo = document.getElementById("formulario-cotizacion");
if (formularioGrupo) {
  const sincronizarModelos = () => {
    seleccion = [...new Set(Array.from(formularioGrupo.querySelectorAll('select[name^="referencia"]')).map((campo) => campo.value).filter(Boolean))].slice(0, 12);
    guardarSeleccion(); actualizarLista();
  };
  formularioGrupo.addEventListener("submit", sincronizarModelos);
  formularioGrupo.querySelectorAll('select[name^="referencia"]').forEach((campo) => campo.addEventListener("change", sincronizarModelos));
  if (Array.from(formularioGrupo.querySelectorAll('select[name^="referencia"]')).some((campo) => campo.value) || location.pathname === "/cotizar/quitar") sincronizarModelos();
}
actualizarLista();

const copiar = document.getElementById("copiar-mensaje");
const mensaje = document.getElementById("mensaje-cotizacion");
const estado = document.getElementById("estado-copia");
if (copiar && mensaje && estado) {
  copiar.hidden = false;
  copiar.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(mensaje.value);
      estado.textContent = "Mensaje copiado. Ya puedes pegarlo donde lo necesites.";
    } catch {
      mensaje.focus();
      mensaje.select();
      estado.textContent = "Seleccionamos el mensaje. Cópialo con Ctrl+C o usa la opción de descarga.";
    }
  });
}

window.addEventListener("zotano:solicitar-seleccion", () => window.dispatchEvent(new CustomEvent("zotano:seleccion", {detail:seleccion.slice()})));
window.addEventListener("zotano:quitar-modelo", evento => {
  if (!seleccion.includes(evento.detail)) return;
  seleccion = seleccion.filter(id => id !== evento.detail);
  guardarSeleccion(); actualizarLista();
});
