// Client report: the "Save as PDF" button.
document.querySelectorAll("[data-print]").forEach((button) => button.addEventListener("click", () => window.print()));

// The page where a client picks its creators: how many are ticked, and what they cost together.
const pick = document.getElementById("kr-pick");
if (pick) {
    const ticks = [...document.querySelectorAll("input[form=kr-pick]")], [count, total] = ["count", "total"].map((what) => pick.querySelector(`[data-kr-${what}]`));
    const number = (text) => Number(text.replace(/[^\d.]/g, "")) || 0, sum = () => ticks.reduce((all, t) => all + (t.checked ? Number(t.dataset.cost) : 0), 0);
    const fixed = [number(count.textContent) - ticks.filter((t) => t.checked).length, number(total.textContent) - sum()];  // those the team booked already
    const show = () => {
        count.textContent = fixed[0] + ticks.filter((t) => t.checked).length;
        total.textContent = `${pick.dataset.symbol} ${Math.round(fixed[1] + sum()).toLocaleString("en-MY")}`;
    };
    ticks.forEach((t) => t.addEventListener("change", show));
    show();
}
