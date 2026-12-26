bindDeleteAction('container');

function bindContainerAction(selector, action) {
    document.querySelectorAll(selector).forEach(button => {
        button.addEventListener('click', function() {
            const containerId = this.getAttribute('data-id');
            showSpinner();
            disableAllActions();

            fetch(`/container/api/${encodeURIComponent(containerId)}/${action}`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken
                },
            })
            .then(response => handleResponse(response))
            .catch(error => handleError(error));
        });
    });
}

bindContainerAction('.start-btn', 'start');
bindContainerAction('.restart-btn', 'restart');
bindContainerAction('.stop-btn', 'stop');

document.querySelectorAll('.inspect-json-btn').forEach(btn => {
    btn.addEventListener('click', async function() {
        const id = this.getAttribute('data-id');
        if (!id) return;
        showSpinner();
        try {
            const resp = await fetch(`/container/api/${encodeURIComponent(id)}/inspect`);
            const data = await parseResponseBody(resp);
            hideSpinner();
            if (!resp.ok || !data) {
                if (typeof showFlashMessage === 'function') {
                    showFlashMessage((data && data.message) || 'Failed to load inspect data.', 'error');
                }
                return;
            }
            openJsonModal(`Inspect ${id.slice(0, 12)}`, data);
        } catch {
            hideSpinner();
            if (typeof showFlashMessage === 'function') {
                showFlashMessage('Failed to load inspect data.', 'error');
            }
        }
    });
});
