// Se carga en el <head>: el tema guardado se aplica antes de pintar la página
const temaGuardado = localStorage.getItem("tema");
if (temaGuardado) {
    document.documentElement.setAttribute("data-bs-theme", temaGuardado);
}

document.addEventListener("DOMContentLoaded", function () {
    const btn = document.getElementById("toggle-theme");
    if (!btn) {
        console.error("Botón 'toggle-theme' no encontrado");
        return;
    }
    const html = document.documentElement;

    btn.addEventListener("click", function () {
        const current = html.getAttribute("data-bs-theme");
        const next = current === "dark" ? "light" : "dark";
        html.setAttribute("data-bs-theme", next);
        localStorage.setItem("tema", next);
    });
});
