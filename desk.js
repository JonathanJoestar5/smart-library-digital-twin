"use strict";
const $ = id => document.getElementById(id);
const copyId = id => "BK-" + String(id).padStart(3, "0");
const number = n => n.toLocaleString();
const state = { category: "", page: 1, issueId: null, requestId: 0 };
let searchTimer;

function element(tag, text, className) {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
}

async function api(route, body) {
    const options = body ? {
        method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(body)
    } : {};
    const response = await fetch("/api/" + route, options);
    const result = await response.json();
    if (!response.ok) throw Error(result.error || "The desk could not complete this request.");
    return result;
}

async function refresh() {
    const ticket = ++state.requestId;
    const params = new URLSearchParams({
        query: $("search").value, status: $("status").value,
        category: state.category, page: String(state.page)
    });
    try {
        const result = await api("catalog?" + params);
        if (ticket !== state.requestId) return;
        render(result);
    } catch (err) {
        if (ticket === state.requestId) $("message").textContent = err.message;
    }
}

function renderCategories(categories, total) {
    const items = [{category:"", n:total}, ...categories];
    $("categories").replaceChildren();
    $("choices").replaceChildren();
    for (const item of items) {
        const active = item.category === state.category;
        const button = element("button", item.category || "All categories", active ? "cat active" : "cat");
        button.setAttribute("aria-pressed", active);
        button.append(element("small", number(item.n)));
        button.onclick = () => { state.category = item.category; state.page = 1; refresh(); };
        $("categories").append(button);
        if (item.category) $("choices").append(element("option", item.category));
    }
}

function showDialog(id) {
    const dialog = $(id);
    dialog.querySelector("form").reset();
    dialog.querySelector("[role=alert]").textContent = "";
    dialog.showModal();
    return dialog;
}

function bookRow(book) {
    const row = element("div", "", "row");
    const info = element("div", "");
    const metadata = [book.author, book.category, book.shelf].filter(Boolean).join(" · ");
    info.append(element("div", copyId(book.id), "copy"), element("div", book.title, "title"), element("div", metadata, "meta"));
    if (!book.available) {
        const loan = [book.borrower && "Member " + book.borrower, book.due && "Due " + book.due].filter(Boolean);
        if (loan.length) info.append(element("div", loan.join(" · "), "loan"));
    }
    const button = element("button", book.available ? "Issue" : "Return", "action");
    button.setAttribute("aria-label", button.textContent + " " + copyId(book.id));
    button.onclick = async () => {
        if (book.available) {
            state.issueId = book.id;
            $("issueTitle").textContent = book.title + " · " + copyId(book.id);
            showDialog("issueDialog");
            return;
        }
        button.disabled = true;
        try {
            await api("return", {id:book.id});
            $("message").textContent = copyId(book.id) + " returned.";
        } catch (err) {
            $("message").textContent = err.message;
        } finally {
            button.disabled = false;
            await refresh();
        }
    };
    row.append(info, element("span", book.available ? "Available" : "On loan", book.available ? "badge" : "badge out"), button);
    return row;
}

function render(data) {
    $("name").textContent = data.name;
    document.title = data.name + " · Circulation desk";
    document.querySelectorAll(".stat b").forEach((node,i) => node.textContent = number(data.status[i]));
    renderCategories(data.categories, data.status[0]);
    $("rows").replaceChildren(...data.books.map(bookRow));
    if (!data.matches) $("rows").append(element("p", data.status[0] ? "No copies match these filters." : "Add a book or import your catalog to begin."));
    const first = (data.page - 1) * data.page_size + 1;
    $("count").textContent = data.matches ? number(first) + "–" + number(first + data.books.length - 1) + " of " + number(data.matches) : "0 copies";
    state.page = data.page;
    $("page").textContent = "Page " + number(data.page) + " of " + number(data.pages);
    $("prev").disabled = data.page <= 1;
    $("next").disabled = data.page >= data.pages;
}

function bindForm(id, submit) {
    const dialog = $(id);
    const form = dialog.querySelector("form");
    dialog.querySelector(".cancel").onclick = () => dialog.close();
    form.onsubmit = async event => {
        event.preventDefault();
        const save = form.querySelector(".primary");
        save.disabled = true;
        try {
            const message = await submit(Object.fromEntries(new FormData(form)));
            dialog.close();
            $("message").textContent = message;
        } catch (err) {
            dialog.querySelector("[role=alert]").textContent = err.message;
        } finally {
            save.disabled = false;
            await refresh();
        }
    };
}

function resetFilters(query = "") {
    state.category = ""; state.page = 1;
    $("status").value = ""; $("search").value = query;
}

bindForm("addDialog", async data => {
    const result = await api("add", data);
    resetFilters(copyId(result.id));
    return "Added " + copyId(result.id) + " to the catalog.";
});
bindForm("issueDialog", async data => {
    await api("issue", {...data, id:state.issueId});
    return copyId(state.issueId) + " issued.";
});
bindForm("nameDialog", async data => {
    await api("name", data);
    return "Library name saved.";
});
bindForm("csvDialog", async data => {
    if (data.file.size > 4 * 1024 * 1024) throw Error("Choose a file smaller than 4 MiB.");
    const result = await api("import", {csv:await data.file.text()});
    resetFilters();
    return number(result.count) + " copies imported.";
});
$("add").onclick = () => showDialog("addDialog");
$("import").onclick = () => showDialog("csvDialog");
$("settings").onclick = () => {
    const dialog = showDialog("nameDialog");
    dialog.querySelector("input").value = $("name").textContent;
};
$("search").oninput = () => {
    clearTimeout(searchTimer); state.page = 1; ++state.requestId;
    searchTimer = setTimeout(refresh, 160);
};
$("status").onchange = () => { state.page = 1; refresh(); };
function turnPage(step) {
    state.page += step; refresh();
    document.querySelector(".head").scrollIntoView({block:"start"});
}
$("prev").onclick = () => turnPage(-1);
$("next").onclick = () => turnPage(1);
window.addEventListener("focus", refresh);
refresh();

// Planning uses a read-only snapshot. Each reader needs one copy of each selected work.
const selectedWorks = new Set();
let plannerStock = new Map();
let stockReady = false;
let stockRequest = 0;
const normalizeWork = value => value.normalize("NFKC").trim().replace(/\s+/g, " ").toLowerCase();

async function loadPlannerStock() {
    const ticket = ++stockRequest;
    stockReady = false;
    $("planTime").textContent = "Reading current stock…";
    renderPlan();
    try {
        const catalog = await api("library");
        if (ticket !== stockRequest) return;
        const works = new Map();
        for (const book of catalog.books) {
            const key = JSON.stringify([normalizeWork(book.title), normalizeWork(book.author)]);
            if (!works.has(key)) {
                works.set(key, {key, title:book.title, author:book.author, total:0, available:0});
            }
            const work = works.get(key);
            work.total += 1;
            work.available += Number(book.available);
        }
        plannerStock = works;
        stockReady = true;
        $("planTime").textContent = "Stock checked at " + new Date().toLocaleTimeString() + ".";
    } catch (err) {
        if (ticket !== stockRequest) return;
        $("planTime").textContent = "Could not check stock. Use Refresh stock to try again.";
    }
    renderPlan();
}

function renderMatches() {
    const query = normalizeWork($("planSearch").value);
    const matches = $("titleMatches");
    matches.replaceChildren();
    for (const work of plannerStock.values()) {
        if (selectedWorks.has(work.key) || !normalizeWork(work.title + " " + work.author).includes(query)) continue;
        const add = element("button", "+ " + work.title + " · " + work.author, "planMatch");
        add.onclick = () => {
            selectedWorks.add(work.key);
            $("planSearch").value = "";
            renderPlan();
            $("planSearch").focus();
        };
        matches.append(add);
        if (matches.childElementCount === 4) break;
    }
    if (!matches.childElementCount) {
        matches.append(element("small", query ? "No additional titles match this search." : "No more catalog titles to add."));
    }
}

function renderPlan() {
    $("titleMatches").replaceChildren();
    $("planRows").replaceChildren();
    $("setSummary").textContent = "";
    if (!stockReady) return;
    renderMatches();
    const readers = $("readers").valueAsNumber;
    if (!$("readers").value || !$("readers").validity.valid || !Number.isSafeInteger(readers)) {
        $("setSummary").textContent = "Enter a whole number of readers between 1 and 100,000.";
        return;
    }
    if (!selectedWorks.size) {
        $("setSummary").textContent = "Choose a title above to check your first set.";
        return;
    }
    let sets = readers;
    for (const key of selectedWorks) {
        const [title, author] = JSON.parse(key);
        const work = plannerStock.get(key) || {title, author, available:0, total:0};
        sets = Math.min(sets, work.available);
        const shortage = Math.max(0, readers - work.available);
        const extra = Math.max(0, readers - work.total);
        const fromReturns = shortage - extra;
        const row = element("div", "", "planRow");
        const info = element("div", "");
        info.append(element("strong", work.title), element("div", work.author, "meta"),
            element("div", number(work.available) + " available of " + number(work.total) + " owned", "meta"));
        let detail = "Enough copies for every reader.";
        if (shortage) {
            const needs = [];
            if (fromReturns) needs.push(number(fromReturns) + (fromReturns === 1 ? " return" : " returns"));
            if (extra) needs.push(number(extra) + (extra === 1 ? " additional copy" : " additional copies"));
            detail = number(shortage) + " short. Need " + needs.join(" and ") + ".";
        }
        info.append(element("div", detail, shortage ? "planGap" : "planReady"));
        const remove = element("button","Remove","action");
        remove.setAttribute("aria-label","Remove " + work.title);
        remove.onclick = () => { selectedWorks.delete(key); renderPlan(); };
        row.append(info, remove);
        $("planRows").append(row);
    }
    $("setSummary").textContent = number(sets) + " of " + number(readers) + " readers can receive the full list now.";
}

$("openPlanner").onclick = () => { $("planner").showModal(); loadPlannerStock(); };
$("closePlanner").onclick = () => $("planner").close();
$("checkStock").onclick = loadPlannerStock;
$("planSearch").oninput = () => { if (stockReady) renderMatches(); };
$("readers").oninput = renderPlan;
