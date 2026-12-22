// Client report: the "Save as PDF" button.
document.querySelectorAll("[data-print]").forEach((button) => button.addEventListener("click", () => window.print()));
