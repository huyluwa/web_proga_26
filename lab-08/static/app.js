"use strict";

const result = document.querySelector("#result");

async function request(path, method = "GET", data) {
    result.textContent = "Отправляю запрос…";
    try {
        const options = {method, credentials: "same-origin"};
        if (data !== undefined) {
            options.headers = {"Content-Type": "application/json"};
            options.body = JSON.stringify(data);
        }
        const response = await fetch("/api" + path, options);
        const isJson = response.headers.get("Content-Type")?.includes("application/json");
        const body = isJson ? await response.json() : null;
        const details = body ? "\n" + JSON.stringify(body, null, 2) : "";
        result.textContent = `HTTP ${response.status}${details}`;
        return response.ok;
    } catch (error) {
        result.textContent = "Сбой соединения с сервером.";
        return false;
    }
}

document.querySelector("#register").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    data.age = Number(data.age);
    if (await request("/auth/register", "POST", data)) {
        form.reset();
        document.querySelector("#login input[name=email]").value = data.email;
        document.querySelector("#login input[name=password]").focus();
    }
});

document.querySelector("#login").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    if (await request("/auth/login", "POST", Object.fromEntries(new FormData(form)))) {
        form.elements.password.value = "";
        await request("/profile");
    }
});

document.querySelector("#profile").addEventListener("click", () => request("/profile"));
document.querySelector("#logout").addEventListener("click", () => request("/auth/logout", "POST"));
