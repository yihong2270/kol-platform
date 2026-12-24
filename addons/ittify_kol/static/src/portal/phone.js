// Putting InstaKOL on the home screen. Chrome on Android asks by itself once this button is pressed; on an iPhone people do it from the Share menu, as the lines below the button say.
(function () {
    "use strict";
    const button = document.querySelector("[data-install]");
    if (!button) { return; }
    let ask = null;
    window.addEventListener("beforeinstallprompt", (event) => { event.preventDefault(); ask = event; button.hidden = false; });
    window.addEventListener("appinstalled", () => { button.hidden = true; });
    button.addEventListener("click", async () => {
        if (!ask) { return; }
        ask.prompt();
        await ask.userChoice;
        ask = null;
        button.hidden = true;
    });
}());
