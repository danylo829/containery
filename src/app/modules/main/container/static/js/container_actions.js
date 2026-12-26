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
