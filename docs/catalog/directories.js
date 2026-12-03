"use strict";

// Both directories use the same query-string, reset and keyboard behavior.
function directoryFilters(definitions, render, clearGroup = () => {}) {
    const get = id => document.getElementById(id);
    const params = new URLSearchParams(location.search);
    const search = get("q"), order = get("sort");
    const controls = [];
    const defaults = order.value;
    search.value = params.get("q") || "";
    if ([...order.options].some(o => o.value === params.get("sort"))) order.value = params.get("sort");
    for (const [id, title, prompt, choices] of definitions) {
        const label = document.createElement("label");
        label.textContent = title;
        const field = document.createElement("select");
        field.className = "form-select";
        field.id = id;
        field.add(new Option(prompt, ""));
        for (const [key, name] of choices) field.add(new Option(name, key));
        field.value = params.get(id) || "";
        if (field.selectedIndex < 0) field.selectedIndex = 0;
        label.append(field);
        get("directory-filters").append(label);
        field.onchange = render;
        controls.push([field, title]);
    }
    search.oninput = order.onchange = render;
    get("reset").onclick = () => {
        search.value = "";
        order.value = defaults;
        for (const [field] of controls) field.value = "";
        clearGroup();
        render();
        search.focus();
    };
    return function sync(group = "") {
        const state = new URLSearchParams();
        const tokens = get("tokens");
        tokens.replaceChildren();
        function token(label, remove, focus) {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = label + " ×";
            button.setAttribute("aria-label", "Remove " + label);
            button.onclick = () => { remove(); render(); focus.focus(); };
            tokens.append(button);
        }
        for (const [field, title] of [[search, "Search"], ...controls]) {
            if (!field.value) continue;
            state.set(field.id, field.value);
            const value = field === search ? field.value : field.selectedOptions[0].text;
            token(title + " · " + value, () => { field.value = ""; }, field);
        }
        if (group) state.set("group", group);
        if (order.value !== defaults) state.set("sort", order.value);
        get("active-filters").hidden = !tokens.childElementCount && !group;
        history.replaceState(null, "", location.pathname + (state.size ? "?" + state : ""));
        return state;
    };
}
