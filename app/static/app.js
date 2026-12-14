// PUT и DELETE: CSRF-токен передаётся в заголовке X-CSRFToken
const token = document.querySelector('meta[name="csrf-token"]').content;

async function send(url, method, body) {
  const response = await fetch(url, {
    method,
    headers: {
      "X-CSRFToken": token,
      "Accept": "application/json",
      ...(body && { "Content-Type": "application/json" }),
    },
    body: body && JSON.stringify(body),
  });
  if (response.ok) return location.reload();
  const data = await response.json().catch(() => ({}));
  const status = document.getElementById("status");
  status.textContent = data.error || `Ошибка ${response.status}`;
  status.hidden = false;
}

document.querySelectorAll(".role-select").forEach((select) =>
  select.addEventListener("change", () => send(select.dataset.url, "PUT", { role: select.value }))
);

document.querySelectorAll(".delete-user").forEach((button) =>
  button.addEventListener("click", () => {
    if (confirm(`Удалить ${button.dataset.email}?`)) send(button.dataset.url, "DELETE");
  })
);
