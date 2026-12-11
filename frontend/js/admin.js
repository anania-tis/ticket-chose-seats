
const API_URL = "http://127.0.0.1:8000";

const loginSection = document.getElementById("login-section");
const dashboardSection = document.getElementById("dashboard-section");
const loginForm = document.getElementById("login-form");
const eventForm = document.getElementById("event-form");
const logoutButton = document.getElementById("logout-button");
const adminMessage = document.getElementById("admin-message");
const adminEvents = document.getElementById("admin-events");

let accessToken = null;

function showMessage(message, type = "info") {
    adminMessage.textContent = message;
    adminMessage.dataset.type = type;
}

async function apiRequest(path, options = {}) {
    const response = await fetch(`${API_URL}${path}`, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(accessToken
                ? { Authorization: `Bearer ${accessToken}` }
                : {}),
            ...options.headers
        }
    });

    const data = response.status === 204
        ? null
        : await response.json();

    if (!response.ok) {
        throw new Error(data?.detail || "Ocorreu um erro na operação.");
    }

    return data;
}

async function login(email, password) {
    const response = await fetch(`${API_URL}/api/admins/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password })
    });

    const data = await response.json();

    if (!response.ok) {
        throw new Error(data.detail || "Falha na autenticação.");
    }

    return data;
}


async function loadEvents() {
    const events = await apiRequest("/events/");

    adminEvents.replaceChildren();

    if (events.length === 0) {
        adminEvents.textContent = "Ainda não existem eventos registados.";
        return;
    }

    events.forEach((event) => {
        const article = document.createElement("article");
        const title = document.createElement("h4");
        const venue = document.createElement("p");
        const date = document.createElement("p");
        const editButton = document.createElement("button");
        const deleteButton = document.createElement("button");

        title.textContent = event.name;
        venue.textContent = `Local: ${event.venue}`;
        date.textContent = `Data: ${new Date(event.starts_at).toLocaleString("pt-PT")}`;

        editButton.type = "button";
        editButton.textContent = "Editar";

        editButton.addEventListener("click", () => {
            document.getElementById("event-id").value = event.id;
            document.getElementById("event-name").value = event.name;
            document.getElementById("event-venue").value = event.venue;
            document.getElementById("event-description").value = event.description || "";
            document.getElementById("event-image").value = event.image_url || "";

            const localDate = new Date(event.starts_at);
            const timezoneOffset = localDate.getTimezoneOffset() * 60000;
            document.getElementById("event-date").value =
                new Date(localDate.getTime() - timezoneOffset)
                    .toISOString()
                    .slice(0, 16);

            document.getElementById("save-event-button").textContent = "Guardar alterações";
            document.getElementById("cancel-edit-button").hidden = false;

            showMessage(`A editar: ${event.name}`);
            document.getElementById("event-form").scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        });
        
        deleteButton.type = "button";
        deleteButton.textContent = "Eliminar";

        deleteButton.addEventListener("click", async () => {
            const confirmed = confirm(
                `Tens a certeza de que pretendes eliminar "${event.name}"?`
            );

            if (!confirmed) {
                return;
            }

            try {
                showMessage("A eliminar evento...");

                await apiRequest(`/events/${event.id}`, {
                    method: "DELETE"
                });

                await loadEvents();

                showMessage("Evento eliminado com sucesso.", "success");

            } catch (error) {
                showMessage(error.message, "error");
            }
        });
        

        article.append(title, venue, date, editButton, deleteButton);
        adminEvents.appendChild(article);
    });
}


loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const email = document.getElementById("admin-email").value.trim();
    const password = document.getElementById("admin-password").value;

    try {
        showMessage("A autenticar...");

        const result = await login(email, password);
        accessToken = result.access_token;

        loginSection.hidden = true;
        dashboardSection.hidden = false;
        logoutButton.hidden = false;

        loginForm.reset();

        await loadEvents();
        showMessage("Autenticação efectuada com sucesso.", "success");

    } catch (error) {
        showMessage(error.message, "error");
    }
});


eventForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const eventId = document.getElementById("event-id").value;

    const payload = {
        name: document.getElementById("event-name").value.trim(),
        venue: document.getElementById("event-venue").value.trim(),
        description: document.getElementById("event-description").value.trim() || null,
        starts_at: new Date(
            document.getElementById("event-date").value
        ).toISOString(),
        image_url: document.getElementById("event-image").value.trim() || null
    };

    try {
        const isEditing = Boolean(eventId);

        showMessage(
            isEditing ? "A actualizar evento..." : "A criar evento..."
        );

        await apiRequest(
            isEditing ? `/events/${eventId}` : "/events/",
            {
                method: isEditing ? "PUT" : "POST",
                body: JSON.stringify(payload)
            }
        );

        eventForm.reset();
        document.getElementById("event-id").value = "";
        document.getElementById("save-event-button").textContent = "Criar evento";
        document.getElementById("cancel-edit-button").hidden = true;

        await loadEvents();

        showMessage(
            isEditing ? "Evento actualizado com sucesso." : "Evento criado com sucesso.",
            "success"
        );

    } catch (error) {
        showMessage(error.message, "error");
    }
});


logoutButton.addEventListener("click", () => {
    accessToken = null;

    dashboardSection.hidden = true;
    loginSection.hidden = false;
    logoutButton.hidden = true;

    adminEvents.replaceChildren();
    eventForm.reset();

    showMessage("Sessão terminada.");
});


const cancelEditButton = document.getElementById("cancel-edit-button");

cancelEditButton.addEventListener("click", () => {
    eventForm.reset();

    document.getElementById("event-id").value = "";
    document.getElementById("save-event-button").textContent = "Criar evento";

    cancelEditButton.hidden = true;

    showMessage("Edição cancelada.");
});

