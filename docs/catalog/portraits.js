"use strict";

// Term files use separate service codes for Hughes's two appointments.
const justicePortrait = (() => {
    let catalog;
    return (code, name, large = false) => {
        const id = String(code) === "75" ? "63" : String(code);
        const frame = document.createElement(large ? "figure" : "span");
        frame.className = large ? "justice-likeness" : "justice-thumb";
        const fallback = document.createElement("span");
        fallback.setAttribute("aria-hidden", "true");
        fallback.textContent = name.replace(/,?\s+(Jr\.?|II)$/i, "").split(/\s+/)
            .filter((_, i, parts) => !i || i === parts.length - 1).map(w => w[0]).join("");
        frame.append(fallback);
        if (!catalog) catalog = fetch("catalog/portraits.json?v=1")
            .then(response => response.ok ? response.json() : null).catch(() => null);
        catalog.then(entries => {
            const record = entries?.[id];
            if (!record?.url || !/^\d+$/.test(id)) {
                if (large) frame.remove();
                return;
            }
            const img = new Image();
            img.loading = large ? "eager" : "lazy";
            img.decoding = "async";
            img.alt = large ? "Portrait of " + name : "";
            img.onload = () => fallback.remove();
            img.onerror = () => {
                img.remove();
                if (large) frame.remove();
            };
            const file = record.url.split("/").pop().replace(/^250px-/, "");
            img.src = "catalog/portraits/" + id + (file.endsWith(".png") ? ".png" : ".jpg");
            frame.append(img);
            if (large) {
                const caption = document.createElement("figcaption");
                const source = document.createElement("a");
                source.href = "https://commons.wikimedia.org/wiki/File:" + file;
                source.textContent = "Wikimedia Commons ↗";
                caption.append([record.credit, record.rights].filter(Boolean).join(" · "), " · ", source);
                frame.append(caption);
            }
        });
        return frame;
    };
})();
