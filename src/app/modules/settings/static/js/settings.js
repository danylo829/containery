// Docker Hosts Management
const statusElems = document.querySelectorAll('.status');
let pendingStatusChecks = 0;

function checkHostStatus(statusElem) {
    if (!statusElem) return;
    const id = statusElem.getAttribute('data-id');
    const versionSpan = document.getElementById(`version-${id}`);
    const checkStartedAt = Date.now();

    statusElem.textContent = 'Loading';
    statusElem.classList.remove('unknown', 'online', 'offline');
    statusElem.classList.add('loading');

    if (pendingStatusChecks === 0) {
        showSpinner();
        disableAllActions();
    }
    pendingStatusChecks += 1;

    fetch(`/settings/docker-hosts/check/${encodeURIComponent(id)}`)
    .then(async response => {
        const elapsed = Date.now() - checkStartedAt;
        if (elapsed < 500) {
            await sleep(500 - elapsed);
        }

        if (response.status === 200) {
            const data = await parseResponseBody(response);
            statusElem.classList.remove('loading', 'unknown', 'offline');
            statusElem.textContent = 'Online';
            statusElem.classList.add('online');

            if (versionSpan && data && data.version) {
                versionSpan.textContent = `v${data.version}`;
                versionSpan.classList.remove('hide');
            }
        } else {
            statusElem.classList.remove('loading', 'unknown', 'online');
            statusElem.textContent = 'Offline';
            statusElem.classList.add('offline');
            if (versionSpan) {
                versionSpan.classList.add('hide');
            }
        }
    })
    .catch(async () => {
        const elapsed = Date.now() - checkStartedAt;
        if (elapsed < 500) {
            await sleep(500 - elapsed);
        }
        statusElem.textContent = 'Unknown';
        statusElem.classList.remove('loading', 'online', 'offline');
        statusElem.classList.add('unknown');
    })
    .finally(() => {
        pendingStatusChecks -= 1;
        if (pendingStatusChecks <= 0) {
            pendingStatusChecks = 0;
            hideSpinner();
            enableAllActions();
        }
    });
}

statusElems.forEach(checkHostStatus);

document.querySelectorAll('.recheck-host-btn').forEach(btn => {
    btn.addEventListener('click', function() {
        const id = this.getAttribute('data-id');
        checkHostStatus(document.getElementById(`status-${id}`));
    });
});

document.querySelectorAll('.url-input').forEach(input => {
    input.addEventListener('change', function() {
        const id = this.getAttribute('data-id');
        const url = this.value;
        if (!url) return;

        showSpinner();
        disableAllActions();

        fetch(`/settings/docker-hosts/edit/${encodeURIComponent(id)}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken
            },
            body: JSON.stringify({ url })
        })
        .then(response => handleResponse(response))
        .catch(error => handleError(error));
    });
});

document.querySelectorAll('.delete-btn').forEach(button => {
    button.addEventListener('click', function() {
        const id = this.getAttribute('data-id');
        openModal(`/settings/docker-hosts/delete/${encodeURIComponent(id)}`, 'POST', 'Are you sure you want to delete this docker host?', '/settings/docker-hosts');
    });
});

document.querySelectorAll('.enable-checkbox').forEach(checkbox => {
    checkbox.addEventListener('change', async function() {
        const id = this.getAttribute('data-id');
        const isEnabled = this.checked;

        showSpinner();
        disableAllActions();
        await sleep(500);

        fetch(`/settings/docker-hosts/edit/${encodeURIComponent(id)}`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken
            },
            body: JSON.stringify({ enabled: isEnabled })
        })
        .then(response => handleResponse(response))
        .catch(error => handleError(error));
    });
});

// Settings
function resetSetting(fieldName) {
    showSpinner();
    disableAllActions();

    fetch('/settings/reset', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': csrfToken
        },
        body: JSON.stringify({ field_name: fieldName })
    })
    .then(response => handleResponse(response))
    .catch(error => handleError(error));
}

// Test Connection
const testConnectionBtn = document.getElementById('test-connection-btn');
if (testConnectionBtn) {
    testConnectionBtn.addEventListener('click', async function(e) {
        e.preventDefault();
        const urlInput = document.getElementById('docker-host-url');
        const url = urlInput ? urlInput.value : '';

        if (!url) {
            showFlashMessage('Please enter a URL first.', 'error');
            return;
        }

        showSpinner();
        disableAllActions();
        await sleep(500);

        fetch('/settings/docker-hosts/test-connection', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken
            },
            body: JSON.stringify({ url })
        })
        .then(async response => {
            const data = await parseResponseBody(response);
            if (response.ok) {
                const msg = data ? `${data.message} (v${data.version})` : 'Connection successful.';
                showFlashMessage(`Success: ${msg}`, 'success');
            } else {
                const msg = (data && (data.message || data.error)) || 'Connection failed.';
                showFlashMessage(`Error: ${msg}`, 'error');
            }
        })
        .catch(error => {
            showFlashMessage('An error occurred.', 'error');
            console.error(error);
        })
        .finally(() => {
            hideSpinner();
            enableAllActions();
        });
    });
}

document.querySelectorAll('.setting-input').forEach(input => {
    input.addEventListener('change', function() {
        const fieldName = this.name;
        let value = this.value;

        if (value === undefined || value === null || value === '') {
            showFlashMessage('Invalid input value', 'error');
            return;
        }

        if (this.type === 'checkbox') {
            value = this.checked;
        }

        this.classList.remove('error', 'success');

        fetch('/settings/update', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken
            },
            body: JSON.stringify({ [fieldName]: value })
        })
        .then(async response => {
            const data = await parseResponseBody(response);
            if (response.ok) {
                this.classList.add('success');
                setTimeout(() => {
                    this.classList.remove('success');
                }, 2000);
            } else {
                const msg = (data && (data.error || data.message)) || 'Failed to save';
                showFlashMessage(msg, 'error');
                this.classList.add('error');
            }
        })
        .catch(error => {
            handleError(error);
            this.classList.add('error');
        });
    });
});
