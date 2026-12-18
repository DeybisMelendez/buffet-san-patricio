// Comparte un PDF por el menú nativo del móvil (WhatsApp, etc.).
// Si el navegador no soporta compartir archivos, lo descarga.
async function sharePdfFromUrl(url, filename) {
    try {
        const response = await fetch(url);
        if (!response.ok) throw new Error("No se pudo obtener el PDF");
        const blob = await response.blob();
        const file = new File([blob], filename, { type: "application/pdf" });

        if (navigator.canShare && navigator.canShare({ files: [file] })) {
            await navigator.share({ files: [file], title: filename });
            return;
        }

        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(link.href);
    } catch (error) {
        if (error && error.name === "AbortError") return;
        alert("No se pudo compartir el PDF: " + (error.message || error));
    }
}
