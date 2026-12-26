/* Adding an account: we read followers and views ourselves, except where nobody can. There the fold with the two fields opens, and they have to be filled in.
   Without this the server says the same after the form is sent (read_accounts in controllers/join.py). */
for (const fold of document.querySelectorAll("[data-own]")) {
    const link = document.getElementById(fold.dataset.own), fields = Array.from(fold.querySelectorAll("input")), hosts = fold.dataset.hosts.split(" ");
    const look = () => {
        const where = link.value.toLowerCase(), needed = hosts.some((host) => where.includes(host));
        for (const field of fields) field.required = needed;
        if (needed && fields.some((field) => !field.value)) fold.open = true;
    };
    link.addEventListener("input", look);
    look();
}
