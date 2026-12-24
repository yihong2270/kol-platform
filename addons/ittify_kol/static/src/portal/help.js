// Help: the subjects that fit stay while somebody types. Without this the search is an ordinary form.
(function () {
    "use strict";
    const form = document.querySelector("[data-hp-find]");
    if (!form) { return; }
    const box = form.querySelector("input"), none = document.querySelector("[data-hp-none]"), groups = [...document.querySelectorAll(".hp-group")];
    const cards = groups.flatMap((group) => [...group.querySelectorAll("li[data-words]")]);
    form.classList.add("is-quick");
    const look = () => {
        const words = box.value.toLowerCase().split(/\s+/).filter(Boolean);
        cards.forEach((card) => { card.hidden = !words.every((word) => card.dataset.words.includes(word)); });
        groups.forEach((group) => { group.hidden = !group.querySelector("li[data-words]:not([hidden])"); });
        none.hidden = groups.some((group) => !group.hidden);
    };
    box.addEventListener("input", look);
    form.addEventListener("submit", (event) => {  // Enter opens the first one that fits
        event.preventDefault();
        const first = cards.find((card) => !card.hidden);
        if (box.value.trim() && first) { location.href = first.querySelector("a").href; }
    });
}());
