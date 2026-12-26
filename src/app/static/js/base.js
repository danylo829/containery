const csrfMeta = document.querySelector('meta[name="csrf-token"]');
const csrfToken = csrfMeta ? csrfMeta.getAttribute('content') : '';

async function parseResponseBody(response) {
    const contentType = response.headers.get('content-type') || '';
    if (!contentType.includes('application/json')) {
        return null;
    }
    try {
        return await response.json();
    } catch {
        return null;
    }
}

async function handleResponse(response, returnUrl) {
    const data = await parseResponseBody(response);
    if (response.ok) {
        const message = (data && data.message) ? data.message : 'Success!';
        localStorage.setItem('flash_message', message);
        localStorage.setItem('flash_type', 'success');
        if (returnUrl) {
            window.location.href = returnUrl;
            return;
        }
    } else if (response.status === 403) {
        const message = (data && (data.message || data.error)) || 'You do not have permission to perform this action.';
        localStorage.setItem('flash_message', message);
        localStorage.setItem('flash_type', 'error');
    } else {
        const message = (data && (data.message || data.error)) || 'Failed to perform action.';
        localStorage.setItem('flash_message', message);
        localStorage.setItem('flash_type', 'error');
    }

    window.location.reload();
}

function handleError(error) {
    localStorage.setItem('flash_message', `An error occurred: ${error}`);
    localStorage.setItem('flash_type', 'error');
    window.location.reload();
}

function bindDeleteAction(resource) {
    document.querySelectorAll('.delete-btn').forEach(button => {
        button.addEventListener('click', function() {
            const id = this.getAttribute('data-id');
            openModal(
                `/${resource}/api/${encodeURIComponent(id)}/delete`,
                'DELETE',
                `Are you sure you want to delete this ${resource}?`,
                `/${resource}/list`
            );
        });
    });
}

function bindPruneAction(resource, message) {
    document.querySelectorAll('.prune-btn').forEach(button => {
        button.addEventListener('click', function() {
            const url = new URL(window.location);
            openModal(`/${resource}/api/prune${url.search}`, 'POST', message, `/${resource}/list`);
        });
    });
}

const userIcon = document.querySelector('#user-icon');
if (userIcon) {
    userIcon.addEventListener('click', function() {
        const userPanel = document.querySelector('.user-panel');
        if (userPanel) {
            userPanel.classList.toggle('open');
        }
    });
}

const refresh_btn = document.getElementById('refresh-page-btn');
if (refresh_btn != null) {
    refresh_btn.addEventListener('click', function() {
        location.reload();
    });
}

function disableAllActions() {
    document.querySelectorAll('.disable-on-load').forEach(element => {
        element.classList.add('disabled');
        element.setAttribute('disabled', 'disabled');
    });
}

function enableAllActions() {
    document.querySelectorAll('.disable-on-load').forEach(element => {
        element.classList.remove('disabled');
        element.removeAttribute('disabled');
    });
}

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

const attachFilter = (selector, paramName, placeholder, search) => {
    if (!document.querySelector(selector)) return;

    new SlimSelect({
        select: selector,
        settings: {
            showSearch: search || false,
            placeholderText: placeholder,
        },
        events: {
            afterChange: async (newVal) => {
                const values = newVal.map(v => v.value).join(',');
                const url = new URL(window.location);

                localStorage.setItem(paramName + '_filter', values);

                if (values) {
                    url.searchParams.set(paramName, values);
                } else {
                    url.searchParams.delete(paramName);
                }

                await sleep(200);
                window.location = url.toString();
            }
        }
    });
};

function initFilters(filtersConfig) {
    if (typeof SlimSelect === 'undefined') return;

    const url = new URL(window.location);
    let redirect = false;

    filtersConfig.forEach(filter => {
        const urlVal = url.searchParams.get(filter.paramName);
        const lsVal = localStorage.getItem(filter.paramName + '_filter');

        if (urlVal !== null) {
            localStorage.setItem(filter.paramName + '_filter', urlVal);
        } else if (lsVal) {
            url.searchParams.set(filter.paramName, lsVal);
            redirect = true;
        }
    });

    if (redirect) {
        window.location.replace(url.toString());
        return;
    }

    filtersConfig.forEach(filter => {
        attachFilter(filter.selector, filter.paramName, filter.placeholder, filter.search);
    });

    document.querySelectorAll('.clear-filters-btn').forEach(button => {
        button.addEventListener('click', () => {
            filtersConfig.forEach(filter => {
                localStorage.removeItem(filter.paramName + '_filter');
            });
            window.location.href = window.location.pathname;
        });
    });
}
