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

function initBulkSelection(endpoint, resourceLabel = 'item') {
    const selectAll = document.getElementById('select-all-rows');
    const bar = document.getElementById('bulk-action-bar');
    const countEl = document.getElementById('bulk-selected-count');
    if (!bar) return;

    function getCheckboxes() {
        return Array.from(document.querySelectorAll('.row-select'));
    }

    function getSelectedIds() {
        return getCheckboxes().filter(cb => cb.checked).map(cb => cb.value);
    }

    function updateBar() {
        const ids = getSelectedIds();
        const total = getCheckboxes().length;
        bar.classList.toggle('open', ids.length > 0);
        if (countEl) countEl.textContent = `${ids.length} selected`;
        if (selectAll) {
            selectAll.checked = total > 0 && ids.length === total;
            selectAll.indeterminate = ids.length > 0 && ids.length < total;
        }
    }

    if (selectAll) {
        selectAll.addEventListener('change', () => {
            getCheckboxes().forEach(cb => {
                cb.checked = selectAll.checked;
            });
            updateBar();
        });
    }

    document.addEventListener('change', e => {
        if (e.target && e.target.classList && e.target.classList.contains('row-select')) {
            updateBar();
        }
    });

    bar.querySelectorAll('.bulk-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const ids = getSelectedIds();
            if (ids.length === 0) return;
            const action = btn.getAttribute('data-action');
            if (action === 'delete' && !confirm(`Delete ${ids.length} selected ${resourceLabel}(s)?`)) {
                return;
            }
            showSpinner();
            disableAllActions();
            try {
                const resp = await fetch(endpoint, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken,
                    },
                    body: JSON.stringify({ action, ids }),
                });
                await handleResponse(resp);
            } catch (err) {
                handleError(err);
            }
        });
    });
}

function getHostOptions() {
    const sel = document.getElementById('docker_host');
    if (!sel) return [];
    return Array.from(sel.options).map(opt => ({ value: opt.value, label: opt.textContent.trim() }));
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

// Global Command Palette (Ctrl+K / Cmd+K)
(function initCommandPalette() {
    const modal = document.getElementById('cmd-palette-modal');
    const trigger = document.getElementById('cmd-palette-trigger');
    const input = document.getElementById('cmd-palette-input');
    const list = document.getElementById('cmd-palette-list');
    const empty = document.getElementById('cmd-palette-empty');
    if (!modal || !input || !list) return;

    const items = Array.from(list.querySelectorAll('li'));
    let activeIdx = 0;

    function getVisibleItems() {
        return items.filter(el => !el.classList.contains('hidden'));
    }

    function updateSelection(idx) {
        const visible = getVisibleItems();
        items.forEach(el => el.classList.remove('selected'));
        if (visible.length === 0) {
            activeIdx = 0;
            return;
        }
        activeIdx = ((idx % visible.length) + visible.length) % visible.length;
        visible[activeIdx].classList.add('selected');
        visible[activeIdx].scrollIntoView({ block: 'nearest' });
    }

    function filterItems() {
        const q = input.value.trim().toLowerCase();
        let count = 0;
        items.forEach(el => {
            const match = !q || el.textContent.toLowerCase().includes(q);
            el.classList.toggle('hidden', !match);
            if (match) count += 1;
        });
        if (empty) empty.classList.toggle('hidden', count > 0);
        updateSelection(0);
    }

    function openPalette() {
        modal.classList.remove('hidden');
        input.value = '';
        filterItems();
        setTimeout(() => input.focus(), 0);
    }

    function closePalette() {
        modal.classList.add('hidden');
    }

    if (trigger) trigger.addEventListener('click', openPalette);
    modal.addEventListener('click', e => {
        if (e.target === modal) closePalette();
    });
    input.addEventListener('input', filterItems);

    items.forEach(el => {
        el.addEventListener('click', () => {
            const url = el.getAttribute('data-url');
            if (url) window.location.href = url;
        });
    });

    document.addEventListener('keydown', e => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
            e.preventDefault();
            if (modal.classList.contains('hidden')) {
                openPalette();
            } else {
                closePalette();
            }
            return;
        }
        if (modal.classList.contains('hidden')) return;

        if (e.key === 'Escape') {
            closePalette();
        } else if (e.key === 'ArrowDown') {
            e.preventDefault();
            updateSelection(activeIdx + 1);
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            updateSelection(activeIdx - 1);
        } else if (e.key === 'Enter') {
            const visible = getVisibleItems();
            if (visible[activeIdx]) {
                const url = visible[activeIdx].getAttribute('data-url');
                if (url) window.location.href = url;
            }
        }
    });
})();

// Global '/' shortcut to focus page search input
document.addEventListener('keydown', e => {
    if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey) return;
    const target = e.target;
    const isTyping = target && (
        target.tagName === 'INPUT' ||
        target.tagName === 'TEXTAREA' ||
        target.tagName === 'SELECT' ||
        target.isContentEditable
    );
    if (isTyping) return;
    const palette = document.getElementById('cmd-palette-modal');
    if (palette && !palette.classList.contains('hidden')) return;

    const searchInput = document.getElementById('search') || document.getElementById('log-search');
    if (searchInput) {
        e.preventDefault();
        searchInput.focus();
        searchInput.select();
    }
});

// Shared click-to-copy pills & secret env toggles across all detail pages
document.addEventListener('click', async e => {
    const pill = e.target.closest('.copy-id-pill');
    if (pill) {
        const value = pill.getAttribute('data-copy');
        if (!value) return;
        try {
            await navigator.clipboard.writeText(value);
            if (typeof showFlashMessage === 'function') {
                showFlashMessage('Copied to clipboard.', 'success');
            }
        } catch {
            if (typeof showFlashMessage === 'function') {
                showFlashMessage('Failed to copy.', 'error');
            }
        }
        return;
    }

    const toggleBtn = e.target.closest('.secret-toggle-btn');
    if (toggleBtn) {
        const cell = toggleBtn.closest('.env-secret-cell');
        const valueSpan = cell ? cell.querySelector('.secret-value') : null;
        if (!valueSpan) return;
        const showing = toggleBtn.dataset.showing === 'true';
        if (showing) {
            valueSpan.textContent = '••••••••';
            toggleBtn.textContent = 'Show';
            toggleBtn.dataset.showing = 'false';
        } else {
            valueSpan.textContent = valueSpan.getAttribute('data-secret') || '';
            toggleBtn.textContent = 'Hide';
            toggleBtn.dataset.showing = 'true';
        }
    }
});
